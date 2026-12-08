from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.database import session_as_service_role
from app.core.models import Notification


def create_notification(
    *,
    recipient_profile_id: UUID,
    title: str,
    message: str,
    category: str = "SYSTEM",
    link_url: str | None = None,
    db: Session | None = None,
) -> Notification:
    notif = Notification(
        recipient_profile_id=recipient_profile_id,
        title=title,
        message=message,
        category=category,
        link_url=link_url,
    )
    if db is not None:
        db.add(notif)
        db.flush()
        return notif

    with session_as_service_role() as service_db:
        service_db.add(notif)
        service_db.flush()
        return notif
