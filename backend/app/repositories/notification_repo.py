from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import func, select, update

from app.models.notification import Notification
from app.repositories.base import BaseRepository


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    def for_user(self, user_id: uuid.UUID, *, unread_only: bool = False):
        stmt = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        return stmt.order_by(Notification.created_at.desc())

    def unread_count(self, user_id: uuid.UUID) -> int:
        return self.db.execute(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user_id, Notification.is_read.is_(False)
            )
        ).scalar_one()

    def mark_read(self, user_id: uuid.UUID, notification_id: uuid.UUID) -> bool:
        result = self.db.execute(
            update(Notification)
            .where(Notification.id == notification_id, Notification.user_id == user_id)
            .values(is_read=True)
        )
        self.db.flush()
        return result.rowcount > 0

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        result = self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        self.db.flush()
        return result.rowcount
