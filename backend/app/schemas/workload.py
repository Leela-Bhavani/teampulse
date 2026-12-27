from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import Priority, TaskStatus, TimeOffStatus, UserRole


class CapacityBreakdown(BaseModel):
    weekly_capacity_hours: float
    working_days_in_horizon: int
    base_capacity_hours: float
    time_off_hours: float
    effective_capacity_hours: float
    horizon_start: date
    horizon_end: date


class WorkloadEntry(BaseModel):
    user_id: uuid.UUID
    full_name: str
    role: UserRole
    avatar_color: str
    open_tasks: int
    remaining_hours: float
    weighted_load_hours: float
    capacity: CapacityBreakdown
    utilisation: float
    status: str
    critical_tasks: int
    urgent_tasks: int
    overdue_tasks: int
    assumed_estimates: int


class CapacityOverview(BaseModel):
    horizon_start: date
    horizon_end: date
    horizon_days: int
    priority_factors: dict[str, float]
    thresholds: dict[str, float]
    totals: dict[str, float | int]
    entries: list[WorkloadEntry]


class WorkloadRecommendation(BaseModel):
    id: str
    task_id: uuid.UUID | None
    task_title: str | None
    task_status: TaskStatus | None
    priority: Priority | None
    due_date: date | None
    remaining_hours: float | None
    weighted_hours: float | None
    from_user_id: uuid.UUID
    from_user_name: str
    from_utilisation: float
    from_utilisation_after: float
    to_user_id: uuid.UUID | None
    to_user_name: str | None
    to_utilisation: float | None
    to_utilisation_after: float | None
    score: float
    reasons: list[str]


class RecommendationResponse(BaseModel):
    generated_at: datetime
    horizon_start: date
    horizon_end: date
    thresholds: dict[str, float]
    entries: list[WorkloadEntry]
    recommendations: list[WorkloadRecommendation]
    summary: dict[str, int]


class ApplyReassignment(BaseModel):
    task_id: uuid.UUID
    #: the person who should receive the task - a human decision, never inferred
    to_user_id: uuid.UUID
    note: str | None = Field(None, max_length=500)


class TimeOffCreate(BaseModel):
    user_id: uuid.UUID
    start_date: date
    end_date: date
    hours_per_day: float = Field(0, ge=0, le=24, description="Hours *unavailable* per working day")
    reason: str | None = Field(None, max_length=160)


class TimeOffOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    start_date: date
    end_date: date
    hours_per_day: float
    reason: str | None
    status: TimeOffStatus
    created_at: datetime


class ReassignmentResult(BaseModel):
    task_id: uuid.UUID
    title: str
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    previous_assignee_name: str | None
    message: str
