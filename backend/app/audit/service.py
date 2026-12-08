from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.database import session_as_service_role
from app.core.models import AuditLog


def log_audit_event(
    *,
    action: str,
    resource_type: str,
    resource_id: str | UUID | None = None,
    actor_profile_id: UUID | None = None,
    actor_email: str | None = None,
    actor_role: str | None = None,
    department_id: UUID | None = None,
    status: str = "SUCCESS",
    metadata: dict[str, Any] | None = None,
    request: Request | None = None,
    db: Session | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry via service_role.

    Note: Because audit logs are written in an isolated service_role transaction
    (so non-admin actors without audit_logs SELECT policy never fail INSERT ... RETURNING),
    callers that pass a newly created ``department_id`` or ``actor_profile_id`` must
    commit their primary session before calling this helper.
    """
    ip_address: str | None = None
    user_agent: str | None = None
    if request is not None:
        forwarded = request.headers.get("X-Forwarded-For")
        ip_address = forwarded.split(",")[0].strip() if forwarded else (
            request.client.host if request.client else None
        )
        user_agent = request.headers.get("User-Agent")

    entry = AuditLog(
        actor_profile_id=actor_profile_id,
        actor_email=actor_email,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        department_id=department_id,
        status=status,
        metadata_=metadata or {},
        ip_address=ip_address,
        user_agent=user_agent,
    )

    with session_as_service_role() as service_db:
        service_db.add(entry)
        service_db.flush()
        return entry
