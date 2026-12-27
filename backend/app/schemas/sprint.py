from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import Priority, SprintStatus, TaskStatus


class SprintCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    goal: str | None = Field(None, max_length=2000)
    start_date: date
    end_date: date
    capacity_hours: float | None = Field(None, ge=0, le=5000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 90:
            raise ValueError("A sprint may not be longer than 90 days")
        return self


class SprintUpdate(BaseModel):
    name: str | None = Field(None, min_length=3, max_length=120)
    goal: str | None = Field(None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None
    capacity_hours: float | None = Field(None, ge=0, le=5000)


class SprintTaskSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: TaskStatus
    priority: Priority
    assignee_id: uuid.UUID | None = None
    assignee_name: str | None = None
    due_date: date
    weight: float
    progress: int
    sprint_position: int


class BurndownPoint(BaseModel):
    date: str
    remaining_points: float
    ideal_points: float
    completed_points: float


class Burndown(BaseModel):
    sprint_id: uuid.UUID
    start_date: str
    end_date: str
    total_points: float
    remaining_points: float
    ideal_remaining: float
    on_track: bool
    projected_days_over: float
    points: list[BurndownPoint]


class SprintOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    goal: str | None
    status: SprintStatus
    start_date: date
    end_date: date
    capacity_hours: float | None
    committed_points: float | None
    completed_points: float | None
    carried_over_points: float | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    task_count: int
    completed_task_count: int
    blocked_task_count: int
    days_total: int
    days_remaining: int
    time_elapsed_percent: float
    total_points: float
    remaining_points: float
    progress: float
    tasks: list[SprintTaskSummary] | None = None
    burndown: Burndown | None = None


class SprintAssign(BaseModel):
    task_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class SprintCompleteRequest(BaseModel):
    #: optional destination for unfinished work; omit to return it to the backlog
    move_incomplete_to: uuid.UUID | None = None


class SprintCompletionResult(BaseModel):
    sprint: SprintOut
    completed_tasks: int
    carried_over_tasks: int
    carried_over_points: float
    moved_to_sprint_id: str | None = None


class BacklogTask(BaseModel):
    id: uuid.UUID
    title: str
    status: TaskStatus
    priority: Priority
    assignee_id: uuid.UUID | None = None
    assignee_name: str | None = None
    due_date: date
    weight: float
    progress: int


class BacklogOut(BaseModel):
    project_id: uuid.UUID
    total: int
    total_points: float
    open_points: float
    tasks: list[BacklogTask]


class VelocitySprint(BaseModel):
    sprint_id: uuid.UUID
    name: str
    start_date: date
    end_date: date
    duration_days: int
    committed_points: float
    completed_points: float
    carried_over_points: float
    completion_rate: float
    points_per_day: float


class VelocityOut(BaseModel):
    project_id: uuid.UUID
    sprints: list[VelocitySprint]
    completed_sprints: int
    average_completed_points: float
    average_completion_rate: float


class SprintAssignResult(BaseModel):
    sprint: SprintOut
    moved: int


class SprintTaskResult(BaseModel):
    sprint: SprintOut
    extra: dict[str, Any] | None = None
