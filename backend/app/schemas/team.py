from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMModel
from app.schemas.user import UserBrief, UserWorkload


class TeamCreate(ORMModel):
    project_id: uuid.UUID
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    leader_id: uuid.UUID | None = None
    member_ids: list[uuid.UUID] = Field(default_factory=list)


class TeamUpdate(ORMModel):
    name: str | None = Field(None, min_length=2, max_length=160)
    description: str | None = None
    leader_id: uuid.UUID | None = None


class TeamMembersUpdate(ORMModel):
    user_ids: list[uuid.UUID] = Field(default_factory=list)


class TeamSummary(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    name: str
    description: str | None
    leader: UserBrief | None
    member_count: int
    progress: float
    task_count: int
    completed_tasks: int
    open_blockers: int
    created_at: datetime


class TeamDetail(TeamSummary):
    members: list[UserBrief]
    workload: list[UserWorkload]
