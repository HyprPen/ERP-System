from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.auth.provider import get_auth_provider
from app.auth.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.auth.service import (
    authenticate_and_issue_session,
    logout_session,
    refresh_auth_session,
    register_self_service_user,
    request_password_reset,
    reset_password_with_token,
    serialize_current_user,
    verify_email_with_token,
)
from app.core.database import get_db, session_as_service_role
from app.core.exceptions import AppError, NotFoundError, UnauthorizedError, ValidationAppError
from app.core.models import FileAsset, Institution, Profile
from app.core.pagination import ok
from app.core.rate_limit import rate_limit_auth
from app.core.security import (
    REFRESH_COOKIE_NAME,
    CurrentUser,
    get_current_user,
    get_optional_user,
    load_current_user_by_id,
)
from app.storage.service import (
    create_signed_url_for_asset,
    read_asset_bytes,
    save_file_asset,
    validate_image_magic_bytes,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

ALLOWED_AVATAR_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_AVATAR_MIMES = {"image/png", "image/jpeg", "image/webp"}
MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB


@router.post("/login", dependencies=[Depends(rate_limit_auth())])
def login(body: LoginRequest, request: Request, response: Response):
    data = authenticate_and_issue_session(body.email, body.password, request, response)
    return ok(data)


@router.post("/register", status_code=201, dependencies=[Depends(rate_limit_auth())])
async def register(request: Request):
    try:
        raw_body = await request.json()
    except Exception as exc:
        raise ValidationAppError("Invalid JSON request body") from exc
    if not isinstance(raw_body, dict):
        raise ValidationAppError("Request body must be a JSON object")

    parsed = RegisterRequest.model_validate(raw_body)
    data = register_self_service_user(
        raw_body=raw_body,
        email=parsed.email,
        password=parsed.password,
        full_name=parsed.full_name,
        phone=parsed.phone,
        account_type=parsed.account_type,
        request=request,
    )
    return ok(data)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    user: CurrentUser | None = Depends(get_optional_user),
):
    raw_refresh = (body.refresh_token if body and body.refresh_token else None) or request.cookies.get(
        REFRESH_COOKIE_NAME
    )
    data = logout_session(raw_refresh, response, user, request)
    return ok(data)


@router.post("/refresh")
def refresh_token(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
):
    raw_refresh = (body.refresh_token if body and body.refresh_token else None) or request.cookies.get(
        REFRESH_COOKIE_NAME
    )
    data = refresh_auth_session(raw_refresh, response)
    return ok(data)


@router.post("/forgot-password", dependencies=[Depends(rate_limit_auth())])
def forgot_password(body: ForgotPasswordRequest, request: Request):
    data = request_password_reset(body.email, request)
    return ok(data)


@router.post("/reset-password", dependencies=[Depends(rate_limit_auth())])
def reset_password(body: ResetPasswordRequest, request: Request):
    data = reset_password_with_token(body.token, body.new_password, request)
    return ok(data)


@router.post("/verify-email")
def verify_email(body: VerifyEmailRequest, request: Request):
    data = verify_email_with_token(body.token, request)
    return ok(data)


@router.get("/me")
def get_me(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.profile_id)
    return ok(serialize_current_user(user, phone=profile.phone if profile else None))


@router.get("/profile")
def get_profile(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.profile_id)
    if not profile:
        raise NotFoundError("Profile not found")
    return ok(serialize_current_user(user, phone=profile.phone))


@router.patch("/profile")
def update_profile(
    body: ProfileUpdateRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.profile_id)
    if not profile:
        raise NotFoundError("Profile not found")

    if body.full_name is not None:
        profile.full_name = body.full_name.strip()
    if body.phone is not None:
        profile.phone = body.phone.strip() or None
    if body.preferred_theme is not None:
        profile.preferred_theme = body.preferred_theme
    db.flush()
    db.commit()

    log_audit_event(
        action="PROFILE_UPDATED",
        resource_type="profile",
        resource_id=profile.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles) if user.roles else None,
        status="SUCCESS",
        request=request,
        db=db,
    )
    updated_user = load_current_user_by_id(user.profile_id, auth_method=user.auth_method, claims=user.jwt_claims)
    return ok(serialize_current_user(updated_user, phone=profile.phone))


@router.post("/profile/avatar")
async def upload_avatar(
    request: Request,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or "avatar.png"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_AVATAR_EXTS:
        raise ValidationAppError("Avatar must be .png, .jpg, .jpeg, or .webp")
    content_type = (file.content_type or "").lower()
    if content_type and content_type not in ALLOWED_AVATAR_MIMES:
        raise ValidationAppError("Unsupported image MIME type")
    data = await file.read()
    if not data:
        raise ValidationAppError("Uploaded file is empty")
    if len(data) > MAX_AVATAR_BYTES:
        raise AppError("FILE_TOO_LARGE", "Avatar image exceeds 2 MB limit", status_code=413)
    detected_mime = validate_image_magic_bytes(data)

    profile = db.get(Profile, user.profile_id)
    if not profile:
        raise NotFoundError("Profile not found")

    institution_id = profile.institution_id
    if not institution_id:
        from sqlalchemy import select
        inst = db.scalar(select(Institution).limit(1))
        if not inst:
            raise AppError("INSTITUTION_MISSING", "No institution configured", status_code=500)
        institution_id = inst.id

    asset = save_file_asset(
        db,
        institution_id=institution_id,
        bucket="avatars",
        original_filename=filename,
        mime_type=detected_mime,
        data=data,
        owner_profile_id=user.profile_id,
        visibility="PRIVATE",
        entity_type="PROFILE",
        entity_id=user.profile_id,
        subfolder=f"profiles/{user.profile_id}",
    )
    profile.avatar_file_id = asset.id
    db.flush()

    _, signed_url = create_signed_url_for_asset(db, asset.id, user=user)
    db.commit()
    log_audit_event(
        action="PROFILE_AVATAR_UPLOADED",
        resource_type="file_asset",
        resource_id=asset.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles) if user.roles else None,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok({"avatar_file_id": str(asset.id), "signed_url": signed_url})


@router.get("/profile/avatar")
def get_avatar(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.profile_id)
    if not profile or not profile.avatar_file_id:
        raise NotFoundError("Avatar not configured", code="AVATAR_NOT_FOUND")
    asset = db.get(FileAsset, profile.avatar_file_id)
    if not asset:
        raise NotFoundError("Avatar asset not found", code="AVATAR_NOT_FOUND")
    content = read_asset_bytes(asset)
    return Response(
        content=content,
        media_type=asset.mime_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
):
    provider = get_auth_provider()
    with session_as_service_role() as db:
        try:
            provider.authenticate(db, user.email, body.current_password)
        except UnauthorizedError as exc:
            raise UnauthorizedError("Current password is incorrect", code="INVALID_CURRENT_PASSWORD") from exc
        provider.update_password(db, user.profile_id, body.new_password)

    log_audit_event(
        action="AUTH_PASSWORD_CHANGED",
        resource_type="profile",
        resource_id=user.profile_id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles) if user.roles else None,
        status="SUCCESS",
        request=request,
    )
    return ok({"message": "Password changed successfully"})
