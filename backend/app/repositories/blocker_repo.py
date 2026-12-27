from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.blocker import Blocker, BlockerComment
from app.models.enums import BlockerStatus
from app.models.project import Project
from app.repositories.base import BaseRepository


class BlockerRepository(BaseRepository[Blocker]):
    model = Blocker

    def get_detail(self, id_: uuid.UUID) -> Blocker | None:
        return self.db.execute(
            select(Blocker)
            .options(joinedload(Blocker.reported_by), joinedload(Blocker.resolved_by))
            .where(Blocker.id == id_)
        ).scalars().first()

    def search(
        self,
        *,
        project_ids: Sequence[uuid.UUID] | None = None,
        project_id: uuid.UUID | None = None,
        status: list[BlockerStatus] | None = None,
        severity: list[str] | None = None,
        task_id: uuid.UUID | None = None,
    ):
        stmt = select(Blocker).options(
            joinedload(Blocker.reported_by), joinedload(Blocker.resolved_by)
        )
        if project_ids is not None:
            stmt = stmt.where(Blocker.project_id.in_(project_ids))
        if project_id:
            stmt = stmt.where(Blocker.project_id == project_id)
        if status:
            stmt = stmt.where(Blocker.status.in_(status))
        if severity:
            stmt = stmt.where(Blocker.severity.in_(severity))
        if task_id:
            stmt = stmt.where(Blocker.task_id == task_id)
        return stmt.order_by(Blocker.created_at.desc())

    def open_for_project(self, project_id: uuid.UUID) -> Sequence[Blocker]:
        return self.list_all(
            select(Blocker).where(
                Blocker.project_id == project_id,
                Blocker.status.in_([BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]),
            )
        )

    def comments(self, blocker_id: uuid.UUID) -> Sequence[BlockerComment]:
        return self.list_all(
            select(BlockerComment)
            .options(joinedload(BlockerComment.author))
            .where(BlockerComment.blocker_id == blocker_id)
            .order_by(BlockerComment.created_at)
        )
