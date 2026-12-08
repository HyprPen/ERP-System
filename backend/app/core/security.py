from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from urllib.parse import urlparse
from uuid import UUID, uuid4

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError, error_response

bearer_scheme = HTTPBearer(auto_error=False)

ACCESS_COOKIE_NAME = "cc_access_token"
REFRESH_COOKIE_NAME = "cc_refresh_token"


def hash_password(password: str) -> str:
    pw_bytes = password.encode("utf-8")
    if len(pw_bytes) > 72:
        pw_bytes = pw_bytes[:72]
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    if not hashed_password:
        return False
    pw_bytes = plain_password.encode("utf-8")
    if len(pw_bytes) > 72:
        pw_bytes = pw_bytes[:72]
    try:
        return bcrypt.checkpw(pw_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_access_token(
    profile_id: UUID | str,
    email: str,
    expires_minutes: int | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(profile_id),
        "email": email,
        "role": "authenticated",
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            audience="authenticated",
        )
        if not payload.get("sub"):
            raise UnauthorizedError("Invalid token subject", code="INVALID_TOKEN")
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token expired", code="TOKEN_EXPIRED") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid authentication token", code="INVALID_TOKEN") from exc


@dataclass
class CurrentUser:
    profile_id: UUID
    email: str
    full_name: str
    institution_id: UUID | None
    status: str
    email_verified: bool
    preferred_theme: str
    avatar_file_id: UUID | None
    roles: list[str] = field(default_factory=list)
    role_slugs: list[str] = field(default_factory=list)
    permissions: set[str] = field(default_factory=set)
    hod_department_ids: list[UUID] = field(default_factory=list)
    faculty_id: UUID | None = None
    faculty_department_id: UUID | None = None
    student_id: UUID | None = None
    student_department_id: UUID | None = None
    guardian_student_ids: list[UUID] = field(default_factory=list)
    auth_method: str = "bearer"
    jwt_claims: dict[str, Any] = field(default_factory=dict)

    def has_role(self, *role_names: str) -> bool:
        target = set(role_names)
        return bool(target.intersection(self.roles) or target.intersection(self.role_slugs))

    def has_permission(self, permission_code: str) -> bool:
        return permission_code in self.permissions or self.is_super_admin()

    def is_super_admin(self) -> bool:
        return "Super Administrator" in self.roles

    def is_college_admin(self) -> bool:
        return "College Administrator" in self.roles

    def is_exam_controller(self) -> bool:
        return "Examination Controller" in self.roles

    def is_hod(self) -> bool:
        return "Department HOD" in self.roles

    def is_faculty(self) -> bool:
        return "Faculty" in self.roles

    def is_student(self) -> bool:
        return "Student" in self.roles

    def is_guardian(self) -> bool:
        return "Guardian" in self.roles

    def is_auditor(self) -> bool:
        return "Auditor" in self.roles


def _extract_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[str, str]:
    if credentials and credentials.credentials:
        return credentials.credentials, "bearer"
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token, "cookie"
    raise UnauthorizedError("Authentication required", code="UNAUTHORIZED")


def load_current_user_by_id(profile_id: UUID, auth_method: str = "bearer", claims: dict | None = None) -> CurrentUser:
    from app.core.database import session_as_service_role
    from app.core.models import (
        Department,
        Faculty,
        Permission,
        Profile,
        Role,
        RolePermission,
        Student,
        StudentGuardian,
        UserRole,
    )

    with session_as_service_role() as db:
        profile = db.get(Profile, profile_id)
        if not profile:
            raise UnauthorizedError("User profile not found", code="PROFILE_NOT_FOUND")
        if profile.status != "ACTIVE":
            raise ForbiddenError("Account is inactive or suspended", code="ACCOUNT_INACTIVE")

        role_rows = db.execute(
            select(Role.id, Role.name, Role.slug, UserRole.department_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.profile_id == profile.id, UserRole.is_active.is_(True))
        ).all()

        role_ids = [r[0] for r in role_rows]
        role_names = list(dict.fromkeys(r[1] for r in role_rows))
        role_slugs = list(dict.fromkeys(r[2] for r in role_rows))

        hod_dept_ids: list[UUID] = []
        for _, r_name, _, dept_id in role_rows:
            if r_name == "Department HOD" and dept_id is not None and dept_id not in hod_dept_ids:
                hod_dept_ids.append(dept_id)

        dept_hod_rows = db.scalars(
            select(Department.id).where(
                Department.hod_profile_id == profile.id,
                Department.is_active.is_(True),
            )
        ).all()
        for did in dept_hod_rows:
            if did not in hod_dept_ids:
                hod_dept_ids.append(did)

        perms: set[str] = set()
        if role_ids:
            perm_codes = db.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .where(RolePermission.role_id.in_(role_ids))
            ).all()
            perms.update(perm_codes)

        faculty_row = db.execute(
            select(Faculty.id, Faculty.department_id).where(
                Faculty.profile_id == profile.id,
                Faculty.is_archived.is_(False),
            )
        ).first()

        student_row = db.execute(
            select(Student.id, Student.department_id).where(
                Student.profile_id == profile.id,
            )
        ).first()

        guardian_student_ids = list(
            db.scalars(
                select(StudentGuardian.student_id).where(
                    StudentGuardian.guardian_profile_id == profile.id,
                    StudentGuardian.is_verified.is_(True),
                )
            ).all()
        )

        jwt_claims = claims or {
            "sub": str(profile.id),
            "email": profile.email,
            "role": "authenticated",
            "aud": "authenticated",
        }

        return CurrentUser(
            profile_id=profile.id,
            email=profile.email,
            full_name=profile.full_name,
            institution_id=profile.institution_id,
            status=profile.status,
            email_verified=profile.email_verified,
            preferred_theme=profile.preferred_theme,
            avatar_file_id=profile.avatar_file_id,
            roles=role_names,
            role_slugs=role_slugs,
            permissions=perms,
            hod_department_ids=hod_dept_ids,
            faculty_id=faculty_row[0] if faculty_row else None,
            faculty_department_id=faculty_row[1] if faculty_row else None,
            student_id=student_row[0] if student_row else None,
            student_department_id=student_row[1] if student_row else None,
            guardian_student_ids=guardian_student_ids,
            auth_method=auth_method,
            jwt_claims=jwt_claims,
        )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    token, auth_method = _extract_token(request, credentials)
    payload = decode_access_token(token)
    try:
        profile_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject", code="INVALID_TOKEN") from exc
    user = load_current_user_by_id(profile_id, auth_method=auth_method, claims=payload)
    request.state.current_user = user
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser | None:
    try:
        return get_current_user(request, credentials)
    except UnauthorizedError:
        return None


def require_permissions(*required_permissions: str) -> Callable[..., CurrentUser]:
    def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.is_super_admin():
            return user
        missing = [p for p in required_permissions if p not in user.permissions]
        if missing:
            raise ForbiddenError(
                f"Missing required permission(s): {', '.join(missing)}",
                code="PERMISSION_DENIED",
            )
        return user

    return _checker


def require_roles(*allowed_roles: str) -> Callable[..., CurrentUser]:
    def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not user.has_role(*allowed_roles):
            raise ForbiddenError(
                "Insufficient role privileges for this operation",
                code="ROLE_DENIED",
            )
        return user

    return _checker


def _origin_matches_allowed(origin_or_referer: str | None) -> bool:
    if not origin_or_referer:
        return False
    parsed = urlparse(origin_or_referer)
    if not parsed.scheme or not parsed.netloc:
        return False
    normalized = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    allowed = {o.rstrip("/").lower() for o in settings.allowed_origins}
    return normalized in allowed


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

        path = request.url.path
        if path.startswith("/api/v1/auth") or path.startswith("/api/v1/results"):
            response.headers["Cache-Control"] = "no-store"
        return response


class OriginCsrfMiddleware(BaseHTTPMiddleware):
    """Enforce Origin/Referer validation for cookie-authenticated mutations."""

    EXEMPT_PATHS = {
        "/api/v1/auth/login",
        "/api/v1/auth/register",
        "/api/v1/auth/forgot-password",
        "/api/v1/auth/reset-password",
        "/api/v1/auth/verify-email",
    }

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.url.path not in self.EXEMPT_PATHS:
                auth_header = request.headers.get("Authorization", "")
                has_bearer = auth_header.lower().startswith("bearer ")
                has_cookie_session = bool(
                    request.cookies.get(ACCESS_COOKIE_NAME)
                    or request.cookies.get(REFRESH_COOKIE_NAME)
                )
                if not has_bearer and has_cookie_session:
                    origin = request.headers.get("Origin")
                    referer = request.headers.get("Referer")
                    if not (_origin_matches_allowed(origin) or _origin_matches_allowed(referer)):
                        return error_response(
                            request=request,
                            code="CSRF_ORIGIN_MISMATCH",
                            message="Missing or untrusted Origin/Referer header for cookie-authenticated mutation",
                            status_code=403,
                        )
        return await call_next(request)
