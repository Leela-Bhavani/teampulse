from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select

from app.models.milestone import ProjectMilestone
from app.repositories.base import BaseRepository


class MilestoneRepository(BaseRepository[ProjectMilestone]):
    model = ProjectMilestone

    def for_project(self, project_id: uuid.UUID) -> Sequence[ProjectMilestone]:
        return self.list_all(
            select(ProjectMilestone)
            .where(ProjectMilestone.project_id == project_id)
            .order_by(ProjectMilestone.due_date)
        )
