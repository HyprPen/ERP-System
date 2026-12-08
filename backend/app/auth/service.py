from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.auth.provider import get_auth_provider
from app.core.config import settings
from app.core.database import session_as_service_role
from app.core.email_outbox import dispatch_email
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationAppError,
)
from app.core.models import (
    AuthToken,
    AuthUser,
    Institution,
    Profile,
    Role,
    UserRole,
)
from app.core.security import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    CurrentUser,
    create_access_token,
    generate_opaque_token,
    hash_token,
    load_current_user_by_id,
)

FORBIDDEN_REGISTER_FIELDS = {
    "role",
    "roles",
    "role_id",
    "role_ids",
    "role_slug",
    "role_name",
    "student_id",
    "institution_id",
    "department_id",
    "is_superuser",
    "is_admin",
    "permissions",
}


def serialize_current_user(user: CurrentUser, phone: str | None = None) -> dict:
    return {
        "id": str(user.profile_id),
        "email": user.email,
        "full_name": user.full_name,
        "phone": phone,
        "institution_id": str(user.institution_id) if user.institution_id else None,
        "status": user.status,
        "email_verified": user.email_verified,
        "preferred_theme": user.preferred_theme,
        "avatar_file_id": str(user.avatar_file_id) if user.avatar_file_id else None,
        "roles": user.roles,
        "role_slugs": user.role_slugs,
        "permissions": sorted(user.permissions),
        "hod_department_ids": [str(d) for d in user.hod_department_ids],
        "faculty_id": str(user.faculty_id) if user.faculty_id else None,
        "student_id": str(user.student_id) if user.student_id else None,
        "guardian_student_ids": [str(s) for s in user.guardian_student_ids],
    }


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/")


def _issue_token_record(
    db: Session,
    profile_id: UUID,
    token_type: str,
    expires_delta: timedelta,
) -> str:
    raw = generate_opaque_token(32)
    token_record = AuthToken(
        profile_id=profile_id,
        token_type=token_type,
        token_hash=hash_token(raw),
        expires_at=datetime.now(timezone.utc) + expires_delta,
    )
    db.add(token_record)
    db.flush()
    return raw


def authenticate_and_issue_session(
    email: str,
    password: str,
    request: Request,
    response: Response,
) -> dict:
    provider = get_auth_provider()
    with session_as_service_role() as db:
        try:
            auth_user = provider.authenticate(db, email, password)
        except UnauthorizedError:
            log_audit_event(
                action="AUTH_LOGIN_FAILED",
                resource_type="auth",
                actor_email=email.strip().lower(),
                status="DENIED",
                metadata={"reason": "invalid_credentials"},
                request=request,
            )
            raise

        profile = db.get(Profile, auth_user.id)
        if not profile:
            raise UnauthorizedError("Profile not found", code="PROFILE_NOT_FOUND")
        if profile.status != "ACTIVE":
            log_audit_event(
                action="AUTH_LOGIN_BLOCKED",
                resource_type="auth",
                resource_id=profile.id,
                actor_profile_id=profile.id,
                actor_email=profile.email,
                status="DENIED",
                metadata={"profile_status": profile.status},
                request=request,
            )
            raise ForbiddenError("Account is inactive or suspended", code="ACCOUNT_INACTIVE")

        raw_refresh = _issue_token_record(
            db,
            profile.id,
            "REFRESH",
            timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
        access_token = create_access_token(profile.id, profile.email)
        phone = profile.phone

    current_user = load_current_user_by_id(auth_user.id, auth_method="bearer")
    set_auth_cookies(response, access_token, raw_refresh)

    log_audit_event(
        action="AUTH_LOGIN",
        resource_type="auth",
        resource_id=current_user.profile_id,
        actor_profile_id=current_user.profile_id,
        actor_email=current_user.email,
        actor_role=", ".join(current_user.roles) if current_user.roles else None,
        status="SUCCESS",
        request=request,
    )

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": serialize_current_user(current_user, phone=phone),
    }


def register_self_service_user(
    raw_body: dict,
    email: str,
    password: str,
    full_name: str,
    phone: str | None,
    account_type: str,
    request: Request,
) -> dict:
    # Strict privilege escalation guard: reject any client-supplied role/entity overrides
    extra_forbidden = [k for k in raw_body.keys() if k in FORBIDDEN_REGISTER_FIELDS]
    if extra_forbidden:
        log_audit_event(
            action="AUTH_REGISTER_PRIVILEGE_ESCALATION_ATTEMPT",
            resource_type="auth",
            actor_email=email.strip().lower(),
            status="DENIED",
            metadata={"forbidden_fields": extra_forbidden},
            request=request,
        )
        raise ForbiddenError(
            f"Self-registration cannot specify restricted fields: {', '.join(sorted(extra_forbidden))}",
            code="PRIVILEGE_ESCALATION_BLOCKED",
        )

    normalized_type = (account_type or "Student").strip()
    if normalized_type not in {"Student", "Guardian"}:
        raise ForbiddenError(
            "Self-registration is restricted to Student or Guardian accounts only",
            code="ROLE_NOT_ALLOWED",
        )

    provider = get_auth_provider()
    with session_as_service_role() as db:
        institution = db.scalar(
            select(Institution).where(Institution.is_active.is_(True)).order_by(Institution.created_at.asc())
        )
        role = db.scalar(select(Role).where(Role.name == normalized_type))
        if not role:
            raise AppError("ROLE_MISSING", f"System role '{normalized_type}' is not configured", status_code=500)

        auth_user = provider.create_identity(
            db,
            email=email,
            password=password,
            full_name=full_name,
            email_verified=False,
        )

        profile = Profile(
            id=auth_user.id,
            institution_id=institution.id if institution else None,
            email=auth_user.email,
            full_name=full_name.strip(),
            phone=phone.strip() if phone else None,
            status="ACTIVE",
            email_verified=False,
            preferred_theme="system",
        )
        db.add(profile)
        db.flush()

        user_role = UserRole(
            profile_id=profile.id,
            role_id=role.id,
            institution_id=institution.id if institution else None,
            department_id=None,
            assigned_by=profile.id,
            is_active=True,
        )
        db.add(user_role)
        verify_token = _issue_token_record(
            db,
            profile.id,
            "EMAIL_VERIFY",
            timedelta(hours=24),
        )
        db.flush()

        profile_id = profile.id
        profile_email = profile.email

    dispatch_email(
        to_email=profile_email,
        subject="Verify your CampusCore account",
        template="verify_email",
        payload={
            "profile_id": str(profile_id),
            "email": profile_email,
            "token": verify_token,
            "verify_url": f"/verify-email?token={verify_token}",
        },
    )

    log_audit_event(
        action="AUTH_REGISTER",
        resource_type="profile",
        resource_id=profile_id,
        actor_profile_id=profile_id,
        actor_email=profile_email,
        actor_role=normalized_type,
        status="SUCCESS",
        request=request,
    )

    current_user = load_current_user_by_id(profile_id, auth_method="bearer")
    return {
        "user": serialize_current_user(current_user, phone=phone.strip() if phone else None),
        "email_verification_required": True,
        "message": "Registration successful. Please check your email to verify your account.",
    }


def refresh_auth_session(raw_refresh_token: str | None, response: Response) -> dict:
    if not raw_refresh_token:
        raise UnauthorizedError("Refresh token required", code="REFRESH_TOKEN_MISSING")

    token_hash = hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    with session_as_service_role() as db:
        token_row = db.scalar(
            select(AuthToken)
            .where(
                AuthToken.token_hash == token_hash,
                AuthToken.token_type == "REFRESH",
            )
            .with_for_update()
        )
        if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
            raise UnauthorizedError("Invalid or expired refresh token", code="INVALID_REFRESH_TOKEN")

        profile = db.get(Profile, token_row.profile_id)
        if not profile or profile.status != "ACTIVE":
            raise UnauthorizedError("Account is inactive or missing", code="ACCOUNT_INACTIVE")

        token_row.used_at = now
        new_refresh = _issue_token_record(
            db,
            profile.id,
            "REFRESH",
            timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
        access_token = create_access_token(profile.id, profile.email)
        profile_id = profile.id
        phone = profile.phone

    current_user = load_current_user_by_id(profile_id, auth_method="bearer")
    set_auth_cookies(response, access_token, new_refresh)
    return {
        "access_token": access_token,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": serialize_current_user(current_user, phone=phone),
    }


def logout_session(raw_refresh_token: str | None, response: Response, user: CurrentUser | None, request: Request) -> dict:
    if raw_refresh_token:
        token_hash = hash_token(raw_refresh_token)
        with session_as_service_role() as db:
            db.execute(
                update(AuthToken)
                .where(
                    AuthToken.token_hash == token_hash,
                    AuthToken.token_type == "REFRESH",
                    AuthToken.used_at.is_(None),
                )
                .values(used_at=datetime.now(timezone.utc))
            )
    clear_auth_cookies(response)
    if user:
        log_audit_event(
            action="AUTH_LOGOUT",
            resource_type="auth",
            resource_id=user.profile_id,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles) if user.roles else None,
            status="SUCCESS",
            request=request,
        )
    return {"message": "Logged out successfully"}


def request_password_reset(email: str, request: Request) -> dict:
    normalized_email = email.strip().lower()
    with session_as_service_role() as db:
        profile = db.scalar(select(Profile).where(Profile.email == normalized_email))
        if profile and profile.status == "ACTIVE":
            reset_token = _issue_token_record(
                db,
                profile.id,
                "PASSWORD_RESET",
                timedelta(hours=1),
            )
            dispatch_email(
                to_email=profile.email,
                subject="Reset your CampusCore password",
                template="password_reset",
                payload={
                    "profile_id": str(profile.id),
                    "email": profile.email,
                    "token": reset_token,
                    "reset_url": f"/reset-password?token={reset_token}",
                },
            )
            log_audit_event(
                action="AUTH_FORGOT_PASSWORD",
                resource_type="auth",
                resource_id=profile.id,
                actor_profile_id=profile.id,
                actor_email=profile.email,
                status="SUCCESS",
                request=request,
            )

    # Always return generic enumeration-safe response
    return {
        "message": "If an account with that email exists, password reset instructions have been sent."
    }


def reset_password_with_token(token: str, new_password: str, request: Request) -> dict:
    token_hash = hash_token(token)
    now = datetime.now(timezone.utc)
    provider = get_auth_provider()

    with session_as_service_role() as db:
        token_row = db.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.token_type == "PASSWORD_RESET",
            )
        )
        if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
            raise ValidationAppError("Invalid or expired password reset token", code="INVALID_RESET_TOKEN")

        profile = db.get(Profile, token_row.profile_id)
        if not profile:
            raise NotFoundError("Profile not found")

        provider.update_password(db, profile.id, new_password)
        token_row.used_at = now
        # Invalidate all outstanding refresh tokens
        db.execute(
            update(AuthToken)
            .where(
                AuthToken.profile_id == profile.id,
                AuthToken.token_type == "REFRESH",
                AuthToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        profile_id = profile.id
        profile_email = profile.email

    log_audit_event(
        action="AUTH_PASSWORD_RESET",
        resource_type="auth",
        resource_id=profile_id,
        actor_profile_id=profile_id,
        actor_email=profile_email,
        status="SUCCESS",
        request=request,
    )
    return {"message": "Password has been reset successfully."}


def verify_email_with_token(token: str, request: Request) -> dict:
    token_hash = hash_token(token)
    now = datetime.now(timezone.utc)

    with session_as_service_role() as db:
        token_row = db.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.token_type == "EMAIL_VERIFY",
            )
        )
        if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
            raise ValidationAppError("Invalid or expired verification token", code="INVALID_VERIFY_TOKEN")

        profile = db.get(Profile, token_row.profile_id)
        auth_user = db.get(AuthUser, token_row.profile_id)
        if not profile:
            raise NotFoundError("Profile not found")

        profile.email_verified = True
        if auth_user:
            auth_user.email_confirmed_at = now
        token_row.used_at = now
        profile_id = profile.id
        profile_email = profile.email

    log_audit_event(
        action="AUTH_EMAIL_VERIFIED",
        resource_type="profile",
        resource_id=profile_id,
        actor_profile_id=profile_id,
        actor_email=profile_email,
        status="SUCCESS",
        request=request,
    )
    return {"message": "Email verified successfully."}
