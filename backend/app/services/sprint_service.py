"""Agile sprint management: lifecycle, backlog, progress, burndown and velocity.

Scope metric
------------
A task contributes ``task.weight`` points (the same effort weight the progress engine uses, 1.0 by
default). A sprint's *committed* points are snapshotted the moment it is activated, so scope added
mid-sprint shows up as a difference between committed and current scope instead of silently
inflating the denominator.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.models.enums import NotificationType, SprintStatus, TaskStatus
from app.models.sprint import Sprint
from app.models.task import Task
from app.models.user import User
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import broadcast_project_event, create_notifications, project_stakeholder_ids

OPEN_STATUSES = (TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.BLOCKED)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# access helpers
# ---------------------------------------------------------------------------
def _assert_can_plan(db: Session, actor: User, project_id: uuid.UUID) -> None:
    perms = Permissions(db, actor)
    from app.models.project import Project

    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    perms.assert_can_view_project(project)
    if not (perms.can_manage_project(project) or perms._leads_team_in_project(project.id)):
        raise PermissionDeniedError(
            "Only the project manager, a team leader or an administrator can manage sprints"
        )


def _sprint_tasks(db: Session, sprint_id: uuid.UUID) -> list[Task]:
    return list(
        db.execute(select(Task).where(Task.sprint_id == sprint_id).order_by(Task.sprint_position, Task.created_at))
        .scalars()
        .all()
    )


# ---------------------------------------------------------------------------
# serialisation
# ---------------------------------------------------------------------------
def sprint_points(tasks: list[Task]) -> dict[str, float]:
    total = sum(float(t.weight or 0) for t in tasks)
    completed = sum(float(t.weight or 0) for t in tasks if t.status == TaskStatus.COMPLETED)
    return {
        "total_points": round(total, 2),
        "completed_points": round(completed, 2),
        "remaining_points": round(total - completed, 2),
        "progress": round(completed / total * 100, 2) if total else 0.0,
    }


def serialize_sprint(db: Session, sprint: Sprint, *, with_tasks: bool = False) -> dict:
    tasks = _sprint_tasks(db, sprint.id)
    points = sprint_points(tasks)
    today = date.today()
    days_total = max(1, (sprint.end_date - sprint.start_date).days)
    days_remaining = max(0, (sprint.end_date - today).days)
    payload = {
        "id": sprint.id,
        "project_id": sprint.project_id,
        "name": sprint.name,
        "goal": sprint.goal,
        "status": sprint.status,
        "start_date": sprint.start_date,
        "end_date": sprint.end_date,
        "capacity_hours": sprint.capacity_hours,
        "committed_points": sprint.committed_points,
        "completed_points": sprint.completed_points,
        "carried_over_points": sprint.carried_over_points,
        "started_at": sprint.started_at,
        "completed_at": sprint.completed_at,
        "created_at": sprint.created_at,
        "task_count": len(tasks),
        "completed_task_count": sum(1 for t in tasks if t.status == TaskStatus.COMPLETED),
        "blocked_task_count": sum(1 for t in tasks if t.status == TaskStatus.BLOCKED),
        "days_total": days_total,
        "days_remaining": days_remaining,
        "time_elapsed_percent": round(min(100.0, max(0.0, (days_total - days_remaining) / days_total * 100)), 1),
        **points,
    }
    if with_tasks:
        payload["tasks"] = [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "assignee_id": t.assignee_id,
                "assignee_name": t.assignee.full_name if t.assignee else None,
                "due_date": t.due_date,
                "weight": t.weight,
                "progress": t.progress,
                "sprint_position": t.sprint_position,
            }
            for t in tasks
        ]
    if sprint.status == SprintStatus.ACTIVE:
        payload["burndown"] = burndown(db, sprint)
    return payload


# ---------------------------------------------------------------------------
# lifecycle
# ---------------------------------------------------------------------------
def create_sprint(db: Session, *, actor: User, project_id: uuid.UUID, payload) -> Sprint:
    _assert_can_plan(db, actor, project_id)
    if payload.end_date < payload.start_date:
        raise ValidationError("end_date must be on or after start_date")
    duplicate = db.execute(
        select(Sprint).where(Sprint.project_id == project_id, Sprint.name == payload.name)
    ).scalars().first()
    if duplicate:
        raise ConflictError("A sprint with this name already exists in the project")
    sprint = Sprint(
        project_id=project_id,
        name=payload.name.strip(),
        goal=payload.goal,
        status=SprintStatus.PLANNED,
        start_date=payload.start_date,
        end_date=payload.end_date,
        capacity_hours=payload.capacity_hours,
        created_by_id=actor.id,
        position=0,
    )
    db.add(sprint)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="SPRINT_CREATED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=project_id,
        summary=f"{actor.full_name} created sprint “{sprint.name}”",
    )
    return sprint


def _resolve_sprint(db: Session, actor: User, sprint_id: uuid.UUID) -> Sprint:
    sprint = db.get(Sprint, sprint_id)
    if not sprint:
        raise NotFoundError("Sprint not found")
    from app.models.project import Project

    project = db.get(Project, sprint.project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    return sprint


def get_sprint(db: Session, *, actor: User, sprint_id: uuid.UUID) -> Sprint:
    return _resolve_sprint(db, actor, sprint_id)


def list_sprints(
    db: Session, *, actor: User, project_id: uuid.UUID, status_filter: list[str] | None = None
) -> list[dict]:
    from app.models.project import Project

    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    stmt = select(Sprint).where(Sprint.project_id == project_id)
    if status_filter:
        stmt = stmt.where(Sprint.status.in_(status_filter))
    rows = db.execute(stmt.order_by(Sprint.start_date.desc())).scalars().all()
    return [serialize_sprint(db, row) for row in rows]


def update_sprint(db: Session, *, actor: User, sprint_id: uuid.UUID, payload) -> Sprint:
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    if sprint.status == SprintStatus.COMPLETED:
        raise ConflictError("Completed sprints are immutable")
    data = payload.model_dump(exclude_unset=True)
    if data.get("name") and data["name"] != sprint.name:
        duplicate = db.execute(
            select(Sprint).where(
                Sprint.project_id == sprint.project_id, Sprint.name == data["name"], Sprint.id != sprint.id
            )
        ).scalars().first()
        if duplicate:
            raise ConflictError("A sprint with this name already exists in the project")
    new_start = data.get("start_date", sprint.start_date)
    new_end = data.get("end_date", sprint.end_date)
    if new_end < new_start:
        raise ValidationError("end_date must be on or after start_date")
    for key, value in data.items():
        setattr(sprint, key, value)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="SPRINT_UPDATED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=f"{actor.full_name} updated sprint “{sprint.name}”",
    )
    return sprint


def delete_sprint(db: Session, *, actor: User, sprint_id: uuid.UUID) -> None:
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    if sprint.status == SprintStatus.ACTIVE:
        raise ConflictError("Complete the sprint before deleting it")
    tasks = _sprint_tasks(db, sprint.id)
    for task in tasks:
        task.sprint_id = None
        task.sprint_position = 0
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="SPRINT_DELETED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=f"{actor.full_name} deleted sprint “{sprint.name}” ({len(tasks)} task(s) returned to the backlog)",
    )
    db.delete(sprint)
    db.flush()


def activate_sprint(db: Session, *, actor: User, sprint_id: uuid.UUID) -> Sprint:
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    if sprint.status != SprintStatus.PLANNED:
        raise ConflictError("Only planned sprints can be started")
    active = db.execute(
        select(Sprint).where(Sprint.project_id == sprint.project_id, Sprint.status == SprintStatus.ACTIVE)
    ).scalars().first()
    if active:
        raise ConflictError(f"Sprint “{active.name}” is already active. Complete it first.")
    tasks = _sprint_tasks(db, sprint.id)
    if not tasks:
        raise ValidationError("Add at least one task before starting the sprint")
    sprint.status = SprintStatus.ACTIVE
    sprint.started_at = _now()
    sprint.committed_points = sprint_points(tasks)["total_points"]
    db.flush()
    recipients = project_stakeholder_ids(db, sprint.project_id)
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.SPRINT_STARTED,
        title=f"Sprint “{sprint.name}” started",
        message=f"{sprint.committed_points} points committed until {sprint.end_date.isoformat()}.",
        link=f"/sprints?project={sprint.project_id}",
        project_id=sprint.project_id,
        exclude_user_id=actor.id,
    )
    broadcast_project_event(
        db,
        sprint.project_id,
        "sprint:started",
        {"sprint_id": str(sprint.id), "name": sprint.name, "committed_points": sprint.committed_points},
    )
    log_activity(
        db,
        actor=actor,
        action="SPRINT_STARTED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=f"{actor.full_name} started sprint “{sprint.name}” with {sprint.committed_points} points",
    )
    return sprint


def complete_sprint(
    db: Session,
    *,
    actor: User,
    sprint_id: uuid.UUID,
    move_incomplete_to: uuid.UUID | None = None,
) -> dict:
    """Close a sprint: snapshot results and explicitly return unfinished work to the backlog.

    Incomplete tasks are **never** silently marked done - they leave the sprint (or move to the
    sprint the caller nominates) and are reported as carry-over.
    """
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    if sprint.status != SprintStatus.ACTIVE:
        raise ConflictError("Only an active sprint can be completed")

    target: Sprint | None = None
    if move_incomplete_to:
        target = db.get(Sprint, move_incomplete_to)
        if not target or target.project_id != sprint.project_id:
            raise ValidationError("Target sprint must belong to the same project")
        if target.id == sprint.id:
            raise ValidationError("Cannot move unfinished work into the sprint being closed")

    tasks = _sprint_tasks(db, sprint.id)
    completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
    incomplete = [t for t in tasks if t.status != TaskStatus.COMPLETED]
    points = sprint_points(tasks)

    sprint.status = SprintStatus.COMPLETED
    sprint.completed_at = _now()
    sprint.committed_points = sprint.committed_points or points["total_points"]
    sprint.completed_points = points["completed_points"]
    sprint.carried_over_points = round(sum(float(t.weight or 0) for t in incomplete), 2)

    for task in incomplete:
        task.sprint_id = target.id if target else None
        task.sprint_position = 0
    db.flush()

    recipients = project_stakeholder_ids(db, sprint.project_id)
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.SPRINT_COMPLETED,
        title=f"Sprint “{sprint.name}” completed",
        message=(
            f"{len(completed)} task(s) done, {points['completed_points']} of {sprint.committed_points} points. "
            f"{len(incomplete)} task(s) carried over."
        ),
        link=f"/sprints?project={sprint.project_id}",
        project_id=sprint.project_id,
        exclude_user_id=actor.id,
    )
    broadcast_project_event(
        db,
        sprint.project_id,
        "sprint:completed",
        {"sprint_id": str(sprint.id), "completed_points": sprint.completed_points},
    )
    log_activity(
        db,
        actor=actor,
        action="SPRINT_COMPLETED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=(
            f"{actor.full_name} completed sprint “{sprint.name}”: "
            f"{sprint.completed_points}/{sprint.committed_points} points, {len(incomplete)} carried over"
        ),
    )
    return {
        "sprint": serialize_sprint(db, sprint),
        "completed_tasks": len(completed),
        "carried_over_tasks": len(incomplete),
        "carried_over_points": sprint.carried_over_points,
        "moved_to_sprint_id": str(target.id) if target else None,
    }


# ---------------------------------------------------------------------------
# backlog & assignment
# ---------------------------------------------------------------------------
def backlog(db: Session, *, actor: User, project_id: uuid.UUID) -> dict:
    from app.models.project import Project

    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)

    tasks = list(
        db.execute(
            select(Task)
            .where(Task.project_id == project_id, Task.sprint_id.is_(None))
            .order_by(Task.due_date, Task.created_at)
        )
        .scalars()
        .all()
    )
    open_tasks = [t for t in tasks if t.status in OPEN_STATUSES]
    return {
        "project_id": project_id,
        "total": len(tasks),
        "total_points": round(sum(float(t.weight or 0) for t in tasks), 2),
        "open_points": round(sum(float(t.weight or 0) for t in open_tasks), 2),
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "assignee_id": t.assignee_id,
                "assignee_name": t.assignee.full_name if t.assignee else None,
                "due_date": t.due_date,
                "weight": t.weight,
                "progress": t.progress,
            }
            for t in tasks
        ],
    }


def _assignable_task(db: Session, actor: User, task_id: uuid.UUID, project_id: uuid.UUID) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found")
    if task.project_id != project_id:
        raise ValidationError("Task belongs to a different project")
    perms = Permissions(db, actor)
    perms.assert_can_view_task(task)
    if not perms.can_edit_task(task):
        raise PermissionDeniedError("Only planners can move tasks between sprints")
    return task


def assign_tasks(db: Session, *, actor: User, sprint_id: uuid.UUID, task_ids: list[uuid.UUID]) -> dict:
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    if sprint.status == SprintStatus.COMPLETED:
        raise ConflictError("Cannot add work to a completed sprint")

    moved = 0
    for index, task_id in enumerate(task_ids):
        task = _assignable_task(db, actor, task_id, sprint.project_id)
        task.sprint_id = sprint.id
        task.sprint_position = index
        moved += 1
    db.flush()
    broadcast_project_event(
        db,
        sprint.project_id,
        "sprint:updated",
        {"sprint_id": str(sprint.id), "moved": moved},
    )
    log_activity(
        db,
        actor=actor,
        action="SPRINT_SCOPE_CHANGED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=f"{actor.full_name} added {moved} task(s) to sprint “{sprint.name}”",
    )
    return {"sprint": serialize_sprint(db, sprint, with_tasks=True), "moved": moved}


def remove_task(db: Session, *, actor: User, sprint_id: uuid.UUID, task_id: uuid.UUID) -> dict:
    sprint = _resolve_sprint(db, actor, sprint_id)
    _assert_can_plan(db, actor, sprint.project_id)
    task = _assignable_task(db, actor, task_id, sprint.project_id)
    if task.sprint_id != sprint.id:
        raise ValidationError("Task is not part of this sprint")
    task.sprint_id = None
    task.sprint_position = 0
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="SPRINT_SCOPE_CHANGED",
        entity_type="sprint",
        entity_id=sprint.id,
        project_id=sprint.project_id,
        summary=f"{actor.full_name} removed “{task.title}” from sprint “{sprint.name}”",
    )
    return {"sprint": serialize_sprint(db, sprint, with_tasks=True)}


# ---------------------------------------------------------------------------
# analytics
# ---------------------------------------------------------------------------
def burndown(db: Session, sprint: Sprint) -> dict:
    """Actual vs ideal remaining scope per day (scope measured in task points)."""
    tasks = _sprint_tasks(db, sprint.id)
    total = sum(float(t.weight or 0) for t in tasks)
    start = sprint.start_date
    end = sprint.end_date
    days_total = max(1, (end - start).days)
    today = date.today()
    last_observed = min(end, max(start, today))

    series: list[dict] = []
    day = start
    while day <= last_observed:
        day_end = datetime.combine(day, datetime.max.time(), tzinfo=timezone.utc)
        remaining = 0.0
        completed_today = 0.0
        for task in tasks:
            completed_at = _as_utc(task.completed_at)
            if task.status == TaskStatus.COMPLETED and completed_at and completed_at <= day_end:
                if completed_at.date() == day:
                    completed_today += float(task.weight or 0)
                continue
            remaining += float(task.weight or 0)
        elapsed = (day - start).days
        ideal = max(0.0, total * (1 - elapsed / days_total))
        series.append(
            {
                "date": day.isoformat(),
                "remaining_points": round(remaining, 2),
                "ideal_points": round(ideal, 2),
                "completed_points": round(completed_today, 2),
            }
        )
        day += timedelta(days=1)

    actual = series[-1]["remaining_points"] if series else total
    ideal_now = series[-1]["ideal_points"] if series else total
    projected_days_over = 0.0
    if len(series) >= 2:
        burn_rate = (series[0]["remaining_points"] - actual) / max(1, len(series) - 1)
        if burn_rate > 0:
            projected_days_over = round(max(0.0, actual / burn_rate - (days_total - len(series) + 1)), 1)
        else:
            projected_days_over = float(days_total)
    return {
        "sprint_id": sprint.id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "total_points": round(total, 2),
        "remaining_points": round(actual, 2),
        "ideal_remaining": round(ideal_now, 2),
        "on_track": actual <= ideal_now + 0.001,
        "projected_days_over": projected_days_over,
        "points": series,
    }


def velocity(db: Session, *, actor: User, project_id: uuid.UUID) -> dict:
    from app.models.project import Project

    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)

    sprints = list(
        db.execute(
            select(Sprint)
            .where(Sprint.project_id == project_id, Sprint.status == SprintStatus.COMPLETED)
            .order_by(Sprint.end_date)
        )
        .scalars()
        .all()
    )
    items = []
    for sprint in sprints:
        points = sprint_points(_sprint_tasks(db, sprint.id))
        duration = max(1, (sprint.end_date - sprint.start_date).days)
        committed = float(sprint.committed_points or points["total_points"])
        completed = float(sprint.completed_points if sprint.completed_points is not None else points["completed_points"])
        items.append(
            {
                "sprint_id": sprint.id,
                "name": sprint.name,
                "start_date": sprint.start_date,
                "end_date": sprint.end_date,
                "duration_days": duration,
                "committed_points": round(committed, 2),
                "completed_points": round(completed, 2),
                "carried_over_points": round(
                    float(sprint.carried_over_points or max(0.0, committed - completed)), 2
                ),
                "completion_rate": round(completed / committed * 100, 1) if committed else 0.0,
                "points_per_day": round(completed / duration, 2),
            }
        )
    average = round(sum(i["completed_points"] for i in items) / len(items), 2) if items else 0.0
    return {
        "project_id": project_id,
        "sprints": items,
        "completed_sprints": len(items),
        "average_completed_points": average,
        "average_completion_rate": round(
            sum(i["completion_rate"] for i in items) / len(items), 1
        )
        if items
        else 0.0,
    }


def active_sprint_for_project(db: Session, project_id: uuid.UUID) -> Sprint | None:
    return (
        db.execute(
            select(Sprint).where(Sprint.project_id == project_id, Sprint.status == SprintStatus.ACTIVE)
        )
        .scalars()
        .first()
    )
