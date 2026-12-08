from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    recipient_profile_id: UUID
    title: str
    message: str
    category: str
    link_url: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime
