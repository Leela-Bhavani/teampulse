"""Automatic progress calculation.

Documented formula (see README):

    project_progress = sum(weight_i * completion_i) / sum(weight_i) * 100

completion_i is 1.0 for a COMPLETED task and progress_i / 100 otherwise, so an IN_PROGRESS
task at 40% contributes 40% of its weight, never 100%. Tasks without an explicit weight use
DEFAULT_TASK_WEIGHT (1.0), which makes the metric a plain "share of completed work".
Division by zero is guarded: an empty task set yields 0.0.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import DEFAULT_TASK_WEIGHT, TaskStatus
from app.models.task import Task


def task_completion_fraction(task: Task) -> float:
    if task.status == TaskStatus.COMPLETED:
        return 1.0
    progress = max(0, min(100, task.progress or 0))
    return progress / 100.0


def weighted_progress(tasks: Iterable[Task]) -> float:
    total_weight = 0.0
    completed_weight = 0.0
    for task in tasks:
        weight = float(task.weight or DEFAULT_TASK_WEIGHT)
        if weight <= 0:
            weight = DEFAULT_TASK_WEIGHT
        total_weight += weight
        completed_weight += weight * task_completion_fraction(task)
    if total_weight <= 0:
        return 0.0
    return round(min(100.0, (completed_weight / total_weight) * 100.0), 1)


def simple_completion_rate(tasks: Sequence[Task]) -> float:
    """Unweighted completed/total ratio — used for "completion rate" health metrics."""
    if not tasks:
        return 0.0
    completed = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
    return round(completed / len(tasks) * 100.0, 1)


def _tasks(db: Session, **filters) -> list[Task]:
    stmt = select(Task)
    for column, value in filters.items():
        stmt = stmt.where(getattr(Task, column) == value)
    return list(db.execute(stmt).scalars().all())


def project_progress(db: Session, project_id: uuid.UUID) -> float:
    return weighted_progress(_tasks(db, project_id=project_id))


def team_progress(db: Session, team_id: uuid.UUID) -> float:
    return weighted_progress(_tasks(db, team_id=team_id))


def user_progress(db: Session, user_id: uuid.UUID, project_id: uuid.UUID | None = None) -> float:
    tasks = _tasks(db, assignee_id=user_id)
    if project_id:
        tasks = [t for t in tasks if t.project_id == project_id]
    return weighted_progress(tasks)


def task_stats(tasks: Sequence[Task]) -> dict[str, int | float]:
    total = len(tasks)
    by_status = {status.value: 0 for status in TaskStatus}
    for task in tasks:
        by_status[task.status.value] += 1
    return {
        "total": total,
        "completed": by_status[TaskStatus.COMPLETED.value],
        "in_progress": by_status[TaskStatus.IN_PROGRESS.value],
        "in_review": by_status[TaskStatus.IN_REVIEW.value],
        "todo": by_status[TaskStatus.TODO.value],
        "blocked": by_status[TaskStatus.BLOCKED.value],
        "progress": weighted_progress(tasks),
        "completion_rate": simple_completion_rate(tasks),
    }
