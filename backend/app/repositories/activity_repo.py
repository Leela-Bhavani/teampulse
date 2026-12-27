from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select

from app.models.activity_log import ActivityLog
from app.repositories.base import BaseRepository


class ActivityRepository(BaseRepository[ActivityLog]):
    model = ActivityLog

    def feed(self, *, organization_id: uuid.UUID, project_ids: Sequence[uuid.UUID] | None = None, limit: int = 50):
        stmt = select(ActivityLog).where(ActivityLog.organization_id == organization_id)
        if project_ids is not None:
            stmt = stmt.where(ActivityLog.project_id.in_(project_ids))
        return stmt.order_by(ActivityLog.created_at.desc()).limit(limit)
