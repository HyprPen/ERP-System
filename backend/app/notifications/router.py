from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.models import Notification
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions
from app.notifications.schemas import NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(False),
    category: str | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("notifications.read")),
    db: Session = Depends(get_db),
):
    conditions = [Notification.recipient_profile_id == user.profile_id]
    if unread_only:
        conditions.append(Notification.is_read.is_(False))
    if category:
        conditions.append(Notification.category == category.strip().upper())

    where_clause = and_(*conditions)
    total = db.scalar(select(func.count()).select_from(Notification).where(where_clause)) or 0
    unread_count = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.recipient_profile_id == user.profile_id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )

    rows = db.scalars(
        select(Notification)
        .where(where_clause)
        .order_by(Notification.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()

    meta = build_meta(pagination.page, pagination.page_size, total)
    meta["unread_count"] = unread_count
    items = [NotificationOut.model_validate(r).model_dump(mode="json") for r in rows]
    return ok(items, meta)


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    user: CurrentUser = Depends(require_permissions("notifications.read")),
    db: Session = Depends(get_db),
):
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_profile_id == user.profile_id,
        )
    )
    if not notif:
        raise NotFoundError("Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.flush()
    return ok(NotificationOut.model_validate(notif).model_dump(mode="json"))


@router.post("/read-all")
def mark_all_notifications_read(
    user: CurrentUser = Depends(require_permissions("notifications.read")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(Notification)
        .where(
            Notification.recipient_profile_id == user.profile_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    db.flush()
    return ok({"updated_count": result.rowcount or 0})
