from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditLog
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions

router = APIRouter(prefix="/admin/audit-logs", tags=["Audit Logs"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_profile_id: UUID | None
    actor_email: str | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    department_id: UUID | None
    status: str
    metadata: dict
    ip_address: str | None
    user_agent: str | None
    created_at: datetime


@router.get("")
def list_audit_logs(
    actor_email: str | None = Query(None),
    actor_role: str | None = Query(None),
    action: str | None = Query(None),
    resource_type: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    department_id: UUID | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    search: str | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("audit.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if actor_email:
        conditions.append(AuditLog.actor_email.ilike(f"%{actor_email.strip()}%"))
    if actor_role:
        conditions.append(AuditLog.actor_role == actor_role.strip())
    if action:
        conditions.append(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type:
        conditions.append(AuditLog.resource_type == resource_type.strip())
    if status_filter:
        conditions.append(AuditLog.status == status_filter.strip().upper())
    if department_id:
        conditions.append(AuditLog.department_id == department_id)
    if date_from:
        conditions.append(AuditLog.created_at >= date_from)
    if date_to:
        conditions.append(AuditLog.created_at <= date_to)
    if search:
        term = f"%{search.strip()}%"
        conditions.append(
            (AuditLog.action.ilike(term))
            | (AuditLog.actor_email.ilike(term))
            | (AuditLog.resource_type.ilike(term))
            | (AuditLog.resource_id.ilike(term))
        )

    where_clause = and_(*conditions) if conditions else True

    total = db.scalar(select(func.count()).select_from(AuditLog).where(where_clause)) or 0
    order_col = AuditLog.created_at.asc() if pagination.sort_order == "asc" else AuditLog.created_at.desc()
    rows = db.scalars(
        select(AuditLog)
        .where(where_clause)
        .order_by(order_col)
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()

    items = [
        AuditLogOut(
            id=r.id,
            actor_profile_id=r.actor_profile_id,
            actor_email=r.actor_email,
            actor_role=r.actor_role,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            department_id=r.department_id,
            status=r.status,
            metadata=r.metadata_,
            ip_address=r.ip_address,
            user_agent=r.user_agent,
            created_at=r.created_at,
        ).model_dump(mode="json")
        for r in rows
    ]
    return ok(items, build_meta(pagination.page, pagination.page_size, total))
