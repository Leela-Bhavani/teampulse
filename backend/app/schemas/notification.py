from __future__ import annotations

import uuid
from datetime import datetime

from app.models.enums import NotificationType
from app.schemas.common import ORMModel


class NotificationOut(ORMModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    message: str
    link: str | None
    project_id: uuid.UUID | None
    is_read: bool
    created_at: datetime


class UnreadCount(ORMModel):
    unread: int
