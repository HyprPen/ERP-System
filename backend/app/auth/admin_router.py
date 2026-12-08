from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.auth.provider import get_auth_provider
from app.auth.schemas import (
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    AssignUserRoleRequest,
    PermissionOut,
    RoleOut,
)
from app.core.database import get_db, session_as_service_role
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.models import Department, Institution, Permission, Profile, Role, UserRole
from app.core.module_registry import get_all_modules
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, get_current_user, require_permissions

router = APIRouter(prefix="/admin", tags=["Administration"])


def _serialize_user_with_roles(db: Session, profile: Profile) -> dict:
    role_rows = db.execute(
        select(UserRole, Role)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.profile_id == profile.id)
        .order_by(UserRole.created_at.asc())
    ).all()
    roles_out = [
        {
            "user_role_id": str(ur.id),
            "role_id": str(r.id),
            "role_name": r.name,
            "role_slug": r.slug,
            "institution_id": str(ur.institution_id) if ur.institution_id else None,
            "department_id": str(ur.department_id) if ur.department_id else None,
            "is_active": ur.is_active,
        }
        for ur, r in role_rows
    ]
    return {
        "id": str(profile.id),
        "institution_id": str(profile.institution_id) if profile.institution_id else None,
        "email": profile.email,
        "full_name": profile.full_name,
        "phone": profile.phone,
        "status": profile.status,
        "email_verified": profile.email_verified,
        "preferred_theme": profile.preferred_theme,
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        "roles": roles_out,
    }


def _resolve_role(db: Session, role_id: UUID | None, role_name: str | None) -> Role:
    role: Role | None = None
    if role_id:
        role = db.get(Role, role_id)
    elif role_name:
        role = db.scalar(
            select(Role).where((Role.name == role_name.strip()) | (Role.slug == role_name.strip()))
        )
    if not role:
        raise NotFoundError("Role not found", code="ROLE_NOT_FOUND")
    return role


def _target_has_super_admin(db: Session, profile_id: UUID) -> bool:
    return (
        db.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.profile_id == profile_id,
                UserRole.is_active.is_(True),
                Role.name == "Super Administrator",
            )
        )
        or 0
    ) > 0


@router.get("/users")
def list_users(
    search: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    role_name: str | None = Query(None, alias="role"),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("users.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Profile.email.ilike(term)) | (Profile.full_name.ilike(term)))
    if status_filter:
        conditions.append(Profile.status == status_filter.strip().upper())
    if role_name:
        subq = (
            select(UserRole.profile_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.is_active.is_(True),
                (Role.name == role_name.strip()) | (Role.slug == role_name.strip()),
            )
        )
        conditions.append(Profile.id.in_(subq))

    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Profile).where(where_clause)) or 0
    order_col = Profile.created_at.asc() if pagination.sort_order == "asc" else Profile.created_at.desc()
    rows = db.scalars(
        select(Profile)
        .where(where_clause)
        .order_by(order_col)
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()

    items = [_serialize_user_with_roles(db, p) for p in rows]
    return ok(items, build_meta(pagination.page, pagination.page_size, total))


@router.post("/users", status_code=201)
def create_user(
    body: AdminUserCreateRequest,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("users.manage")),
):
    provider = get_auth_provider()
    with session_as_service_role() as db:
        role: Role | None = None
        if body.role_id or body.role_name:
            role = _resolve_role(db, body.role_id, body.role_name)
            if role.name == "Super Administrator" and not actor.is_super_admin():
                raise ForbiddenError(
                    "Only Super Administrator can create or assign Super Administrator accounts",
                    code="SUPERADMIN_REQUIRED",
                )

        inst_id = body.institution_id or actor.institution_id
        if not inst_id:
            inst = db.scalar(select(Institution).where(Institution.is_active.is_(True)).limit(1))
            inst_id = inst.id if inst else None

        if body.department_id:
            dept = db.get(Department, body.department_id)
            if not dept:
                raise NotFoundError("Department not found")

        auth_user = provider.create_identity(
            db,
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            email_verified=body.email_verified,
        )

        profile = Profile(
            id=auth_user.id,
            institution_id=inst_id,
            email=auth_user.email,
            full_name=body.full_name.strip(),
            phone=body.phone.strip() if body.phone else None,
            status=body.status,
            email_verified=body.email_verified,
            preferred_theme="system",
        )
        db.add(profile)
        db.flush()

        if role:
            ur = UserRole(
                profile_id=profile.id,
                role_id=role.id,
                institution_id=inst_id,
                department_id=body.department_id,
                assigned_by=actor.profile_id,
                is_active=True,
            )
            db.add(ur)
            db.flush()

        data = _serialize_user_with_roles(db, profile)

    log_audit_event(
        action="ADMIN_USER_CREATED",
        resource_type="profile",
        resource_id=data["id"],
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        metadata={"target_email": body.email.lower(), "role": role.name if role else None},
        request=request,
    )
    return ok(data)


@router.get("/users/{user_id}")
def get_user(
    user_id: UUID,
    _actor: CurrentUser = Depends(require_permissions("users.read")),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user_id)
    if not profile:
        raise NotFoundError("User not found")
    return ok(_serialize_user_with_roles(db, profile))


@router.patch("/users/{user_id}")
def update_user(
    user_id: UUID,
    body: AdminUserUpdateRequest,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("users.manage")),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user_id)
    if not profile:
        raise NotFoundError("User not found")

    if _target_has_super_admin(db, user_id) and not actor.is_super_admin():
        raise ForbiddenError(
            "College Administrator cannot modify a Super Administrator account",
            code="SUPERADMIN_PROTECTED",
        )

    if user_id == actor.profile_id and body.status and body.status != "ACTIVE":
        raise AppError("SELF_DEACTIVATION_BLOCKED", "You cannot deactivate your own account", status_code=400)

    if body.full_name is not None:
        profile.full_name = body.full_name.strip()
    if body.phone is not None:
        profile.phone = body.phone.strip() or None
    if body.status is not None:
        profile.status = body.status
    if body.preferred_theme is not None:
        profile.preferred_theme = body.preferred_theme
    if body.institution_id is not None:
        profile.institution_id = body.institution_id
    if body.email_verified is not None:
        profile.email_verified = body.email_verified
    db.flush()
    db.commit()

    log_audit_event(
        action="ADMIN_USER_UPDATED",
        resource_type="profile",
        resource_id=profile.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(_serialize_user_with_roles(db, profile))


@router.delete("/users/{user_id}")
def deactivate_user(
    user_id: UUID,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("users.manage")),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user_id)
    if not profile:
        raise NotFoundError("User not found")
    if user_id == actor.profile_id:
        raise AppError("SELF_DEACTIVATION_BLOCKED", "You cannot deactivate your own account", status_code=400)
    if _target_has_super_admin(db, user_id) and not actor.is_super_admin():
        raise ForbiddenError(
            "College Administrator cannot deactivate a Super Administrator account",
            code="SUPERADMIN_PROTECTED",
        )

    profile.status = "INACTIVE"
    db.flush()
    db.commit()

    log_audit_event(
        action="ADMIN_USER_DEACTIVATED",
        resource_type="profile",
        resource_id=profile.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(_serialize_user_with_roles(db, profile))


@router.post("/users/{user_id}/roles", status_code=201)
def assign_user_role(
    user_id: UUID,
    body: AssignUserRoleRequest,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("roles.assign")),
    db: Session = Depends(get_db),
):
    if not body.role_id and not body.role_name:
        raise ValidationAppError("Either role_id or role_name is required")

    target_profile = db.get(Profile, user_id)
    if not target_profile:
        raise NotFoundError("Target user not found")

    role = _resolve_role(db, body.role_id, body.role_name)

    if role.name == "Super Administrator" and not actor.is_super_admin():
        raise ForbiddenError(
            "College Administrator cannot assign Super Administrator role",
            code="SUPERADMIN_ASSIGN_FORBIDDEN",
        )

    # Prevent privileged self-assignment by non-Super Administrators
    if user_id == actor.profile_id and not actor.is_super_admin():
        raise ForbiddenError(
            "Users cannot assign roles to themselves",
            code="SELF_ROLE_ASSIGNMENT_FORBIDDEN",
        )

    if body.department_id:
        dept = db.get(Department, body.department_id)
        if not dept:
            raise NotFoundError("Department not found")

    inst_id = body.institution_id or target_profile.institution_id or actor.institution_id

    existing = db.scalar(
        select(UserRole).where(
            UserRole.profile_id == user_id,
            UserRole.role_id == role.id,
            UserRole.institution_id.is_not_distinct_from(inst_id),
            UserRole.department_id.is_not_distinct_from(body.department_id),
        )
    )
    if existing:
        if existing.is_active:
            raise ConflictError("Role assignment already exists for this user", code="ROLE_ALREADY_ASSIGNED")
        existing.is_active = True
        existing.assigned_by = actor.profile_id
        db.flush()
    else:
        ur = UserRole(
            profile_id=user_id,
            role_id=role.id,
            institution_id=inst_id,
            department_id=body.department_id,
            assigned_by=actor.profile_id,
            is_active=True,
        )
        db.add(ur)
        db.flush()

    db.commit()
    log_audit_event(
        action="USER_ROLE_ASSIGNED",
        resource_type="user_role",
        resource_id=user_id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=body.department_id,
        status="SUCCESS",
        metadata={"role": role.name, "target_user_id": str(user_id)},
        request=request,
        db=db,
    )
    return ok(_serialize_user_with_roles(db, target_profile))


@router.delete("/users/{user_id}/roles/{user_role_id}")
def revoke_user_role(
    user_id: UUID,
    user_role_id: UUID,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("roles.assign")),
    db: Session = Depends(get_db),
):
    ur = db.scalar(
        select(UserRole).where(
            UserRole.id == user_role_id,
            UserRole.profile_id == user_id,
        )
    )
    if not ur:
        raise NotFoundError("Role assignment not found")

    role = db.get(Role, ur.role_id)
    if role and role.name == "Super Administrator" and not actor.is_super_admin():
        raise ForbiddenError(
            "College Administrator cannot revoke Super Administrator role",
            code="SUPERADMIN_REVOKE_FORBIDDEN",
        )
    if user_id == actor.profile_id and not actor.is_super_admin():
        raise ForbiddenError(
            "Users cannot modify their own role assignments",
            code="SELF_ROLE_MODIFICATION_FORBIDDEN",
        )

    ur.is_active = False
    db.flush()
    db.commit()

    log_audit_event(
        action="USER_ROLE_REVOKED",
        resource_type="user_role",
        resource_id=ur.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=ur.department_id,
        status="SUCCESS",
        metadata={"role": role.name if role else None, "target_user_id": str(user_id)},
        request=request,
        db=db,
    )
    target_profile = db.get(Profile, user_id)
    return ok(_serialize_user_with_roles(db, target_profile))


@router.get("/roles")
def list_roles(
    _actor: CurrentUser = Depends(require_permissions("users.read")),
    db: Session = Depends(get_db),
):
    roles = db.scalars(select(Role).order_by(Role.name.asc())).all()
    return ok([RoleOut.model_validate(r).model_dump(mode="json") for r in roles])


@router.get("/permissions")
def list_permissions(
    _actor: CurrentUser = Depends(require_permissions("users.read")),
    db: Session = Depends(get_db),
):
    perms = db.scalars(select(Permission).order_by(Permission.module.asc(), Permission.code.asc())).all()
    return ok([PermissionOut.model_validate(p).model_dump(mode="json") for p in perms])


@router.get("/modules")
def list_modules(
    user: CurrentUser = Depends(get_current_user),
):
    if not (
        user.has_permission("users.read")
        or user.has_permission("audit.read")
        or user.has_permission("academic.read")
    ):
        raise ForbiddenError("Permission denied")
    return ok(get_all_modules())
