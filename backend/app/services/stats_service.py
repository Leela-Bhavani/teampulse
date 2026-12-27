"""Bulk aggregate helpers so list endpoints avoid N+1 query patterns."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.blocker import Blocker
from app.models.enums import BlockerStatus, TaskStatus
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.services.progress_service import weighted_progress


def task_aggregates(db: Session, *, project_ids: Sequence[uuid.UUID] | None = None,
                    team_ids: Sequence[uuid.UUID] | None = None) -> dict[uuid.UUID, dict]:
    """Grouped task statistics keyed by project id (or team id)."""
    key = Task.project_id if team_ids is None else Task.team_id
    stmt = select(Task)
    if project_ids is not None and team_ids is None:
        stmt = stmt.where(Task.project_id.in_(project_ids))
    if team_ids is not None:
        stmt = stmt.where(Task.team_id.in_(team_ids))
    rows = list(db.execute(stmt).scalars().all())

    grouped: dict[uuid.UUID, list[Task]] = {}
    for task in rows:
        group = task.project_id if team_ids is None else task.team_id
        if group is None:
            continue
        grouped.setdefault(group, []).append(task)

    today = date.today()
    result: dict[uuid.UUID, dict] = {}
    for group_id, tasks in grouped.items():
        result[group_id] = {
            "task_count": len(tasks),
            "completed_tasks": sum(1 for t in tasks if t.status == TaskStatus.COMPLETED),
            "in_progress_tasks": sum(1 for t in tasks if t.status == TaskStatus.IN_PROGRESS),
            "blocked_tasks": sum(1 for t in tasks if t.status == TaskStatus.BLOCKED),
            "overdue_tasks": sum(1 for t in tasks if t.status != TaskStatus.COMPLETED and t.due_date < today),
            "progress": weighted_progress(tasks),
        }
    _ = key, func  # imported for readability of the query above
    return result


def blocker_aggregates(db: Session, *, project_ids: Sequence[uuid.UUID] | None = None,
                       team_ids: Sequence[uuid.UUID] | None = None) -> dict[uuid.UUID, dict]:
    open_statuses = [BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]
    if team_ids is None:
        stmt = select(Blocker)
        if project_ids is not None:
            stmt = stmt.where(Blocker.project_id.in_(project_ids))
        rows = list(db.execute(stmt).scalars().all())
        result: dict[uuid.UUID, dict] = {}
        for blocker in rows:
            entry = result.setdefault(blocker.project_id, {"open": 0, "critical": 0})
            if blocker.status in open_statuses:
                entry["open"] += 1
                if blocker.severity.value == "CRITICAL":
                    entry["critical"] += 1
        return result

    # team scoped: resolve through tasks
    task_to_team = dict(
        db.execute(
            select(Task.id, Task.team_id).where(Task.team_id.in_(team_ids))
        ).all()
    )
    stmt = select(Blocker).where(Blocker.task_id.in_(list(task_to_team.keys()) or [uuid.uuid4()]))
    rows = list(db.execute(stmt).scalars().all())
    result = {}
    for blocker in rows:
        team_id = task_to_team.get(blocker.task_id)
        if not team_id:
            continue
        entry = result.setdefault(team_id, {"open": 0, "critical": 0})
        if blocker.status in open_statuses:
            entry["open"] += 1
            if blocker.severity.value == "CRITICAL":
                entry["critical"] += 1
    return result


def team_counts(db: Session, project_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Team.project_id, func.count(Team.id)).where(Team.project_id.in_(project_ids)).group_by(Team.project_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def team_member_counts(db: Session, team_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not team_ids:
        return {}
    rows = db.execute(
        select(TeamMember.team_id, func.count(TeamMember.id))
        .where(TeamMember.team_id.in_(team_ids))
        .group_by(TeamMember.team_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def task_dependency_counts(db: Session, task_ids: Sequence[uuid.UUID]) -> tuple[dict, dict]:
    from app.models.task import TaskDependency

    if not task_ids:
        return {}, {}
    prereq = dict(
        db.execute(
            select(TaskDependency.task_id, func.count(TaskDependency.id))
            .where(TaskDependency.task_id.in_(task_ids))
            .group_by(TaskDependency.task_id)
        ).all()
    )
    dependents = dict(
        db.execute(
            select(TaskDependency.depends_on_task_id, func.count(TaskDependency.id))
            .where(TaskDependency.depends_on_task_id.in_(task_ids))
            .group_by(TaskDependency.depends_on_task_id)
        ).all()
    )
    return prereq, dependents


def open_blocker_counts_by_task(db: Session, task_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not task_ids:
        return {}
    rows = db.execute(
        select(Blocker.task_id, func.count(Blocker.id))
        .where(
            Blocker.task_id.in_(task_ids),
            Blocker.status.in_([BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]),
        )
        .group_by(Blocker.task_id)
    ).all()
    return {row[0]: row[1] for row in rows}
