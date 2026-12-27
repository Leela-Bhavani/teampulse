from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field, model_validator

from app.models.enums import Priority, ProjectStatus
from app.schemas.common import ORMModel
from app.schemas.user import UserBrief


class ProjectCreate(ORMModel):
    key: str = Field(min_length=2, max_length=12, pattern=r"^[A-Z0-9-]+$")
    name: str = Field(min_length=3, max_length=200)
    description: str | None = None
    manager_id: uuid.UUID | None = None
    start_date: date
    deadline: date
    priority: Priority = Priority.MEDIUM
    status: ProjectStatus = ProjectStatus.PLANNING

    @model_validator(mode="after")
    def validate_dates(self):
        if self.deadline < self.start_date:
            raise ValueError("deadline must be on or after start_date")
        return self


class ProjectUpdate(ORMModel):
    name: str | None = Field(None, min_length=3, max_length=200)
    description: str | None = None
    manager_id: uuid.UUID | None = None
    start_date: date | None = None
    deadline: date | None = None
    priority: Priority | None = None
    status: ProjectStatus | None = None


class ProjectHealth(ORMModel):
    status: str
    score: int
    reasons: list[str]
    recommendations: list[str]
    metrics: dict


class ProjectSummary(ORMModel):
    id: uuid.UUID
    key: str
    name: str
    description: str | None
    status: ProjectStatus
    priority: Priority
    start_date: date
    deadline: date
    manager: UserBrief
    progress: float
    task_count: int
    completed_tasks: int
    overdue_tasks: int
    open_blockers: int
    health_status: str
    team_count: int
    days_remaining: int
    created_at: datetime


class ProjectDetail(ProjectSummary):
    health: ProjectHealth
    updated_at: datetime


class MilestoneCreate(ORMModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    due_date: date


class MilestoneUpdate(ORMModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    description: str | None = None
    due_date: date | None = None
    status: str | None = None


class MilestoneOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    due_date: date
    status: str
    completed_at: datetime | None
