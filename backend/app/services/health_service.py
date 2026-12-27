"""Rule-based project health engine (explicitly *not* machine learning).

Every rule below is deterministic, configurable through environment variables and each
classification returns the human-readable reasons that triggered it, plus recommendations.
"""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.blocker import Blocker
from app.models.enums import BlockerStatus, HealthStatus, Priority, ProjectStatus, TaskStatus
from app.models.project import Project
from app.models.task import Task
from app.services.dependency_service import delayed_dependencies
from app.services.progress_service import simple_completion_rate, weighted_progress


def _expected_progress(project: Project, today: date) -> float:
    """Linear burn of the schedule: 0% at start_date, 100% at deadline."""
    total_days = (project.deadline - project.start_date).days
    if total_days <= 0:
        return 100.0 if today >= project.deadline else 0.0
    elapsed = (today - project.start_date).days
    if elapsed <= 0:
        return 0.0
    if elapsed >= total_days:
        return 100.0
    return round(elapsed / total_days * 100, 1)


def evaluate_project(db: Session, project: Project, today: date | None = None) -> dict:
    today = today or date.today()
    tasks: list[Task] = list(
        db.execute(select(Task).where(Task.project_id == project.id)).scalars().all()
    )
    open_statuses = [BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]
    blockers: list[Blocker] = list(
        db.execute(
            select(Blocker).where(Blocker.project_id == project.id, Blocker.status.in_(open_statuses))
        ).scalars().all()
    )

    completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
    overdue = [t for t in tasks if t.status != TaskStatus.COMPLETED and t.due_date < today]
    blocked = [t for t in tasks if t.status == TaskStatus.BLOCKED]
    critical_blockers = [b for b in blockers if b.severity == Priority.CRITICAL]
    high_blockers = [b for b in blockers if b.severity == Priority.HIGH]
    overdue_high = [t for t in overdue if t.priority in (Priority.HIGH, Priority.CRITICAL)]

    progress = weighted_progress(tasks)
    completion_rate = simple_completion_rate(tasks)
    expected = _expected_progress(project, today)
    variance = round(progress - expected, 1)
    days_remaining = (project.deadline - today).days
    dependency_delays = delayed_dependencies(db, project.id)

    reasons: list[str] = []
    recommendations: list[str] = []
    severity_points = 0

    if project.status == ProjectStatus.CANCELLED:
        return {
            "status": HealthStatus.ON_TRACK.value,
            "score": 100,
            "reasons": ["Project is cancelled - health is not tracked."],
            "recommendations": [],
            "metrics": _metrics(tasks, blockers, progress, expected, variance, days_remaining, dependency_delays),
        }

    if project.status == ProjectStatus.COMPLETED or (tasks and len(completed) == len(tasks)):
        return {
            "status": HealthStatus.ON_TRACK.value,
            "score": 100,
            "reasons": ["All tasks are completed."],
            "recommendations": [],
            "metrics": _metrics(tasks, blockers, progress, expected, variance, days_remaining, dependency_delays),
        }

    if not tasks:
        return {
            "status": HealthStatus.ON_TRACK.value,
            "score": 100,
            "reasons": ["No tasks have been created for this project yet."],
            "recommendations": ["Break the project scope down into tasks and assign owners."],
            "metrics": _metrics(tasks, blockers, progress, expected, variance, days_remaining, dependency_delays),
        }

    # ---- DELAYED rules ---------------------------------------------------
    delayed = False
    if days_remaining < 0:
        delayed = True
        reasons.append(f"Deadline passed {abs(days_remaining)} day(s) ago with the project {progress}% complete.")
        recommendations.append("Re-baseline the deadline or de-scope remaining tasks with stakeholders.")
        severity_points += 45

    if len(overdue) >= settings.HEALTH_DELAYED_OVERDUE_TASKS:
        delayed = True
        reasons.append(
            f"{len(overdue)} tasks are overdue (threshold {settings.HEALTH_DELAYED_OVERDUE_TASKS})."
        )
        recommendations.append("Run a backlog triage: re-estimate or reassign the overdue tasks.")
        severity_points += 30

    if variance <= -settings.HEALTH_DELAYED_SCHEDULE_VARIANCE:
        delayed = True
        reasons.append(
            f"Progress is {abs(variance)} points behind the expected schedule "
            f"({progress}% complete vs {expected}% expected)."
        )
        recommendations.append("Add capacity to the critical path or reduce scope for this cycle.")
        severity_points += 30

    # ---- AT RISK rules ---------------------------------------------------
    at_risk = False
    if overdue and not delayed:
        at_risk = True
        reasons.append(f"{len(overdue)} task(s) are past their due date.")
        recommendations.append("Review the overdue tasks with their owners today.")
        severity_points += 12

    if critical_blockers:
        at_risk = True
        reasons.append(f"{len(critical_blockers)} critical blocker(s) remain unresolved.")
        recommendations.append("Escalate critical blockers to the project manager and assign an owner.")
        severity_points += 20
    elif high_blockers:
        at_risk = True
        reasons.append(f"{len(high_blockers)} high-severity blocker(s) remain unresolved.")
        recommendations.append("Resolve high-severity blockers before starting dependent tasks.")
        severity_points += 10

    if overdue_high and not delayed:
        at_risk = True
        reasons.append(f"{len(overdue_high)} high/critical priority task(s) are overdue.")
        severity_points += 10

    if not delayed and variance <= -settings.HEALTH_AT_RISK_SCHEDULE_VARIANCE:
        at_risk = True
        reasons.append(
            f"Schedule variance is {-variance:.1f} points behind plan "
            f"({progress}% vs {expected}% expected)."
        )
        recommendations.append("Check whether remaining estimates still fit the time left.")
        severity_points += 10

    if 0 <= days_remaining <= settings.HEALTH_UPCOMING_DEADLINE_DAYS and progress < settings.HEALTH_UPCOMING_COMPLETION_THRESHOLD:
        at_risk = True
        reasons.append(
            f"Only {days_remaining} day(s) remain and the project is {progress}% complete "
            f"(target {settings.HEALTH_UPCOMING_COMPLETION_THRESHOLD:.0f}%)."
        )
        severity_points += 15

    if dependency_delays:
        at_risk = True
        reasons.append(
            f"{len(dependency_delays)} task(s) are waiting on a delayed prerequisite "
            f"(e.g. \"{dependency_delays[0]['prerequisite_title']}\")."
        )
        recommendations.append("Re-plan the delayed prerequisite or resequence the dependent work.")
        severity_points += 10

    if blocked:
        at_risk = True
        reasons.append(f"{len(blocked)} task(s) are currently marked as blocked.")
        severity_points += 5

    if delayed:
        status = HealthStatus.DELAYED
    elif at_risk:
        status = HealthStatus.AT_RISK
    else:
        status = HealthStatus.ON_TRACK
        reasons.append(
            f"Progress ({progress}%) is tracking at or ahead of the expected {expected}% for this date."
        )
        if not recommendations:
            recommendations.append("Keep the current cadence; no action required.")

    score = max(0, min(100, 100 - severity_points))
    if status != HealthStatus.ON_TRACK and not recommendations:
        recommendations.append("Review the project with the delivery team and update the plan.")

    return {
        "status": status.value,
        "score": score,
        "reasons": reasons,
        "recommendations": recommendations,
        "metrics": _metrics(tasks, blockers, progress, expected, variance, days_remaining, dependency_delays),
    }


def _metrics(tasks, blockers, progress, expected, variance, days_remaining, dependency_delays) -> dict:
    return {
        "total_tasks": len(tasks),
        "completed_tasks": sum(1 for t in tasks if t.status == TaskStatus.COMPLETED),
        "overdue_tasks": sum(1 for t in tasks if t.status != TaskStatus.COMPLETED and t.due_date < date.today()),
        "blocked_tasks": sum(1 for t in tasks if t.status == TaskStatus.BLOCKED),
        "open_blockers": len(blockers),
        "critical_blockers": sum(1 for b in blockers if b.severity == Priority.CRITICAL),
        "progress": progress,
        "expected_progress": expected,
        "schedule_variance": variance,
        "completion_rate": simple_completion_rate(tasks),
        "days_remaining": days_remaining,
        "dependency_delays": len(dependency_delays),
    }


def health_for_project_id(db: Session, project_id: uuid.UUID) -> dict:
    project = db.get(Project, project_id)
    if not project:
        return {"status": HealthStatus.ON_TRACK.value, "score": 100, "reasons": [], "recommendations": [], "metrics": {}}
    return evaluate_project(db, project)
