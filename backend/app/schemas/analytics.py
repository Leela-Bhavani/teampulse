from __future__ import annotations

import uuid

from app.schemas.common import ORMModel
from app.schemas.project import ProjectHealth


class CountByKey(ORMModel):
    key: str
    count: int


class TrendPoint(ORMModel):
    date: str
    created: int
    completed: int


class TeamProgress(ORMModel):
    team_id: uuid.UUID
    team_name: str
    project_name: str
    progress: float
    task_count: int
    completed_tasks: int
    open_blockers: int


class MemberProgress(ORMModel):
    user_id: uuid.UUID
    full_name: str
    avatar_color: str
    progress: float
    assigned_tasks: int
    completed_tasks: int
    overdue_tasks: int
    estimated_hours: float
    is_overloaded: bool


class UpcomingDeadline(ORMModel):
    task_id: uuid.UUID
    title: str
    project_name: str
    due_date: str
    days_left: int
    assignee: str | None
    priority: str
    status: str


class DashboardStats(ORMModel):
    scope: str
    metrics: dict
    task_status_breakdown: list[CountByKey]
    priority_breakdown: list[CountByKey]
    project_status_breakdown: list[CountByKey]
    completion_trend: list[TrendPoint]
    team_progress: list[TeamProgress]
    member_progress: list[MemberProgress]
    upcoming_deadlines: list[UpcomingDeadline]
    projects_at_risk: list["ProjectRiskItem"]
    recent_activity: list[dict]


class ProjectRiskItem(ORMModel):
    id: uuid.UUID
    key: str
    name: str
    status: str
    progress: float
    health: ProjectHealth


DashboardStats.model_rebuild()


class WorkloadEntry(ORMModel):
    user_id: uuid.UUID
    full_name: str
    role: str
    avatar_color: str
    assigned_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    overdue_tasks: int
    completed_tasks: int
    estimated_hours: float
    remaining_hours: float
    progress: float
    is_overloaded: bool
    team_names: list[str]


class WorkloadResponse(ORMModel):
    threshold_hours: float
    threshold_tasks: int
    overloaded_count: int
    entries: list[WorkloadEntry]
