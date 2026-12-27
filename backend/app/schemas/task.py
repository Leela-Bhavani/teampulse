from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field, model_validator

from app.models.enums import Priority, TaskStatus
from app.schemas.common import ORMModel
from app.schemas.user import UserBrief


class TaskCreate(ORMModel):
    project_id: uuid.UUID
    team_id: uuid.UUID | None = None
    title: str = Field(min_length=3, max_length=240)
    description: str | None = None
    assignee_id: uuid.UUID | None = None
    priority: Priority = Priority.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    start_date: date
    due_date: date
    estimated_hours: float | None = Field(None, ge=0, le=1000)
    actual_hours: float | None = Field(None, ge=0, le=5000)
    progress: int = Field(0, ge=0, le=100)
    weight: float = Field(1.0, gt=0, le=100)


class TaskUpdate(ORMModel):
    team_id: uuid.UUID | None = None
    title: str | None = Field(None, min_length=3, max_length=240)
    description: str | None = None
    assignee_id: uuid.UUID | None = None
    priority: Priority | None = None
    status: TaskStatus | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimated_hours: float | None = Field(None, ge=0, le=1000)
    actual_hours: float | None = Field(None, ge=0, le=5000)
    progress: int | None = Field(None, ge=0, le=100)
    weight: float | None = Field(None, gt=0, le=100)


class TaskStatusUpdate(ORMModel):
    status: TaskStatus
    position: int | None = Field(None, ge=0)
    progress: int | None = Field(None, ge=0, le=100)


class TaskProgressUpdate(ORMModel):
    progress: int = Field(ge=0, le=100)


class TaskMove(ORMModel):
    status: TaskStatus
    position: int = Field(ge=0)


class TaskBrief(ORMModel):
    id: uuid.UUID
    title: str
    status: TaskStatus
    priority: Priority
    due_date: date
    assignee: UserBrief | None


class TaskOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    project_key: str
    team_id: uuid.UUID | None
    team_name: str | None
    title: str
    description: str | None
    assignee: UserBrief | None
    created_by: UserBrief
    priority: Priority
    status: TaskStatus
    start_date: date
    due_date: date
    estimated_hours: float | None
    actual_hours: float | None
    progress: int
    weight: float
    position: int
    is_overdue: bool
    dependency_count: int
    blocked_by_count: int
    open_blockers: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class CommentCreate(ORMModel):
    body: str = Field(min_length=1, max_length=4000)


class CommentOut(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID
    body: str
    author: UserBrief
    created_at: datetime


class DependencyCreate(ORMModel):
    task_id: uuid.UUID
    depends_on_task_id: uuid.UUID


class DependencyOut(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID
    task_title: str
    depends_on_task_id: uuid.UUID
    depends_on_title: str
    depends_on_status: TaskStatus
    depends_on_due_date: date
    is_prerequisite_delayed: bool
    created_at: datetime


class TaskGraph(ORMModel):
    prerequisites: list[DependencyOut]
    dependents: list[DependencyOut]
    is_blocked: bool
    blocked_reason: str | None
