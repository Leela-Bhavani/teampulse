"""Smart workload distribution — analysis, explainable recommendations, human-approved moves.

Model
-----
    capacity  = contracted weekly hours − approved time off, over the planning horizon
    load      = Σ remaining hours × priority factor × urgency factor   (open tasks only)
    utilisation = load / capacity × 100

The engine is **advisory by construction**: :func:`recommendations` is a pure read, and the only
write path is :func:`apply_recommendation`, which requires an explicit planner call naming the
task, the destination user and (optionally) a reason. Nothing is ever reassigned automatically.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.models.availability import UserTimeOff
from app.models.enums import NotificationType, Priority, SecurityEventType, TaskStatus, TimeOffStatus
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import broadcast_project_event, create_notifications
from app.services.security_audit import log_security_event

OPEN_STATUSES = (TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.BLOCKED)

#: how much a priority multiplies the remaining effort when we weigh load
PRIORITY_FACTOR = {
    Priority.LOW: 0.8,
    Priority.MEDIUM: 1.0,
    Priority.HIGH: 1.3,
    Priority.CRITICAL: 1.6,
}
PRIORITY_RANK = {Priority.LOW: 0, Priority.MEDIUM: 1, Priority.HIGH: 2, Priority.CRITICAL: 3}

#: fallback estimate when a task has no `estimated_hours` (flagged as assumed in explanations)
DEFAULT_TASK_HOURS = 4.0


def _today() -> date:
    return date.today()


def _working_days(start: date, end: date) -> int:
    days = 0
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            days += 1
        cursor += timedelta(days=1)
    return days


def _horizon() -> tuple[date, date]:
    start = _today()
    return start, start + timedelta(days=settings.WORKLOAD_HORIZON_DAYS)


def _time_off_hours(db: Session, user_id: uuid.UUID, start: date, end: date) -> float:
    windows = (
        db.execute(
            select(UserTimeOff).where(
                UserTimeOff.user_id == user_id,
                UserTimeOff.status == TimeOffStatus.APPROVED,
                UserTimeOff.start_date <= end,
                UserTimeOff.end_date >= start,
            )
        )
        .scalars()
        .all()
    )
    unavailable = 0.0
    for window in windows:
        overlap_start = max(start, window.start_date)
        overlap_end = min(end, window.end_date)
        if overlap_end >= overlap_start:
            # hours_per_day = hours *not* available on each working day of the window
            unavailable += window.hours_per_day * _working_days(overlap_start, overlap_end)
    return unavailable


def capacity_for(db: Session, user: User, *, start: date | None = None, end: date | None = None) -> dict:
    start = start or _today()
    end = end or (_today() + timedelta(days=settings.WORKLOAD_HORIZON_DAYS))
    weekly = float(user.capacity_hours_per_week or settings.WORKLOAD_DEFAULT_CAPACITY_HOURS)
    work_days = _working_days(start, end)
    base = weekly * work_days / 5 if work_days else 0.0
    time_off = _time_off_hours(db, user.id, start, end)
    return {
        "weekly_capacity_hours": round(weekly, 1),
        "working_days_in_horizon": work_days,
        "base_capacity_hours": round(base, 1),
        "time_off_hours": round(time_off, 1),
        "effective_capacity_hours": round(max(0.0, base - time_off), 1),
        "horizon_start": start,
        "horizon_end": end,
    }


def _task_effective_hours(task: Task, today: date) -> tuple[float, float, float, bool]:
    """(effective hours, remaining hours, urgency factor, estimate_assumed)"""
    assumed = task.estimated_hours is None
    estimate = float(task.estimated_hours) if task.estimated_hours is not None else DEFAULT_TASK_HOURS
    remaining = max(0.0, estimate * (1 - (task.progress or 0) / 100))
    urgency = 1.0
    if task.due_date < today:
        urgency = settings.WORKLOAD_OVERDUE_MULTIPLIER
    elif (task.due_date - today).days <= settings.WORKLOAD_URGENT_DUE_DAYS:
        urgency = settings.WORKLOAD_URGENT_MULTIPLIER
    effective = remaining * PRIORITY_FACTOR.get(Priority(task.priority), 1.0) * urgency
    return effective, remaining, urgency, assumed


def _load_for(db: Session, user: User, *, tasks: list[Task] | None = None) -> dict:
    today = _today()
    stmt = select(Task).where(Task.assignee_id == user.id, Task.status.in_(OPEN_STATUSES))
    user_tasks = tasks if tasks is not None else list(db.execute(stmt).scalars().all())
    load = 0.0
    remaining_total = 0.0
    urgent = overdue = assumed_count = 0
    critical = 0
    for task in user_tasks:
        effective, remaining, urgency, assumed = _task_effective_hours(task, today)
        load += effective
        remaining_total += remaining
        assumed_count += int(assumed)
        critical += int(Priority(task.priority) == Priority.CRITICAL)
        overdue += int(task.due_date < today)
        urgent += int(task.due_date <= today + timedelta(days=settings.WORKLOAD_URGENT_DUE_DAYS))
    capacity = capacity_for(db, user)
    effective_capacity = capacity["effective_capacity_hours"]
    utilisation = (load / effective_capacity * 100) if effective_capacity > 0 else (100.0 if load > 0 else 0.0)
    status = _status_for(utilisation)
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "role": user.role,
        "avatar_color": user.avatar_color,
        "open_tasks": len(user_tasks),
        "remaining_hours": round(remaining_total, 1),
        "weighted_load_hours": round(load, 1),
        "capacity": capacity,
        "utilisation": round(utilisation, 1),
        "status": status,
        "critical_tasks": critical,
        "urgent_tasks": urgent,
        "overdue_tasks": overdue,
        "assumed_estimates": assumed_count,
        "tasks": user_tasks,
    }


def _status_for(utilisation: float) -> str:
    if utilisation > settings.WORKLOAD_OVERLOAD_PERCENT:
        return "OVERLOADED"
    if utilisation >= settings.WORKLOAD_WARNING_PERCENT:
        return "WARNING"
    if utilisation < 50:
        return "UNDERUTILISED"
    return "BALANCED"


def _scoped_user_ids(db: Session, actor: User, project_id: uuid.UUID | None, team_id: uuid.UUID | None) -> list[uuid.UUID]:
    perms = Permissions(db, actor)
    ids: set[uuid.UUID] = set()
    if team_id:
        team = db.get(Team, team_id)
        if not team:
            raise NotFoundError("Team not found")
        perms.assert_can_view_project(db.get(Project, team.project_id))
        ids |= set(db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team_id)).scalars().all())
        if team.leader_id:
            ids.add(team.leader_id)
        return [i for i in ids if i]
    if project_id:
        project = db.get(Project, project_id)
        if not project:
            raise NotFoundError("Project not found")
        perms.assert_can_view_project(project)
        ids.add(project.manager_id)
        teams = db.execute(select(Team.id).where(Team.project_id == project_id)).scalars().all()
        if teams:
            ids |= set(db.execute(select(TeamMember.user_id).where(TeamMember.team_id.in_(teams))).scalars().all())
            ids |= set(db.execute(select(Team.leader_id).where(Team.id.in_(teams))).scalars().all())
        ids |= set(
            db.execute(select(ProjectMember.user_id).where(ProjectMember.project_id == project_id)).scalars().all()
        )
        return [i for i in ids if i]
    visible = perms.visible_project_ids()
    stmt = select(Task.assignee_id).where(Task.assignee_id.is_not(None))
    if visible is not None:
        stmt = stmt.where(Task.project_id.in_(visible or [uuid.uuid4()]))
    ids |= set(db.execute(stmt).scalars().all())
    if actor.role.value == "DEVELOPER":
        ids.add(actor.id)
    return [i for i in ids if i]


def capacity_overview(
    db: Session, *, actor: User, project_id: uuid.UUID | None = None, team_id: uuid.UUID | None = None
) -> dict:
    """Per-person capacity vs weighted load with the inputs that produced them."""
    user_ids = _scoped_user_ids(db, actor, project_id, team_id)
    users = list(
        db.execute(
            select(User).where(User.id.in_(user_ids or [uuid.uuid4()]), User.is_active.is_(True)).order_by(User.full_name)
        )
        .scalars()
        .all()
    )
    entries = []
    for user in users:
        entry = _load_for(db, user)
        entry.pop("tasks", None)
        entries.append(entry)
    horizon_start, horizon_end = _horizon()
    return {
        "horizon_start": horizon_start,
        "horizon_end": horizon_end,
        "horizon_days": settings.WORKLOAD_HORIZON_DAYS,
        "priority_factors": {p.value: f for p, f in PRIORITY_FACTOR.items()},
        "thresholds": {
            "overload_percent": settings.WORKLOAD_OVERLOAD_PERCENT,
            "warning_percent": settings.WORKLOAD_WARNING_PERCENT,
            "target_percent": settings.WORKLOAD_TARGET_PERCENT,
        },
        "totals": {
            "people": len(entries),
            "overloaded": sum(1 for e in entries if e["status"] == "OVERLOADED"),
            "warning": sum(1 for e in entries if e["status"] == "WARNING"),
            "underutilised": sum(1 for e in entries if e["status"] == "UNDERUTILISED"),
            "total_load_hours": round(sum(e["weighted_load_hours"] for e in entries), 1),
            "total_capacity_hours": round(sum(e["capacity"]["effective_capacity_hours"] for e in entries), 1),
        },
        "entries": entries,
    }


def _eligible_receiver_ids(db: Session, task: Task, donor_id: uuid.UUID) -> list[uuid.UUID]:
    """Who may legally take this task: same team when a team is set, otherwise project participants."""
    user_ids: set[uuid.UUID] = set()
    if task.team_id:
        team = db.get(Team, task.team_id)
        if team:
            user_ids |= set(
                db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team.id)).scalars().all()
            )
            if team.leader_id:
                user_ids.add(team.leader_id)
    else:
        project = db.get(Project, task.project_id)
        if project:
            user_ids.add(project.manager_id)
            teams = db.execute(select(Team.id).where(Team.project_id == project.id)).scalars().all()
            if teams:
                user_ids |= set(
                    db.execute(select(TeamMember.user_id).where(TeamMember.team_id.in_(teams))).scalars().all()
                )
                user_ids |= set(
                    db.execute(select(Team.leader_id).where(Team.id.in_(teams))).scalars().all()
                )
            user_ids |= set(
                db.execute(
                    select(ProjectMember.user_id).where(ProjectMember.project_id == project.id)
                ).scalars().all()
            )
    user_ids.discard(donor_id)
    return [uid for uid in user_ids if uid]


def recommendations(
    db: Session,
    *,
    actor: User,
    project_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    limit: int = 10,
) -> dict:
    """Deterministic rebalancing suggestions with the arithmetic that justifies each one."""
    overview = capacity_overview(db, actor=actor, project_id=project_id, team_id=team_id)
    today = _today()
    loads: dict[uuid.UUID, dict] = {}
    user_objects: dict[uuid.UUID, User] = {}
    for entry in overview["entries"]:
        loads[entry["user_id"]] = entry
    if loads:
        for user in db.execute(select(User).where(User.id.in_(list(loads.keys())))).scalars().all():
            user_objects[user.id] = user

    overloaded = sorted(
        [e for e in overview["entries"] if e["status"] == "OVERLOADED"],
        key=lambda e: e["utilisation"],
        reverse=True,
    )

    results: list[dict] = []
    for donor_entry in overloaded:
        donor = user_objects.get(donor_entry["user_id"])
        if not donor:
            continue
        donor_tasks = list(
            db.execute(
                select(Task)
                .where(Task.assignee_id == donor.id, Task.status.in_(OPEN_STATUSES))
                .order_by(Task.due_date)
            )
            .scalars()
            .all()
        )
        donor_tasks.sort(
            key=lambda t: (-PRIORITY_RANK.get(Priority(t.priority), 1), t.due_date, float(t.weight or 0))
        )
        moved_any = False
        for task in donor_tasks:
            effective, remaining, urgency, assumed = _task_effective_hours(task, today)
            if effective <= 0:
                continue
            donor_after = (
                (donor_entry["weighted_load_hours"] - effective)
                / max(1e-6, donor_entry["capacity"]["effective_capacity_hours"])
                * 100
            )
            if donor_entry["utilisation"] - donor_after < 5:
                continue  # moving this task would not meaningfully help

            best: tuple[float, dict, User] | None = None
            for receiver_id in _eligible_receiver_ids(db, task, donor.id):
                receiver = user_objects.get(receiver_id) or db.get(User, receiver_id)
                if not receiver or not receiver.is_active:
                    continue
                receiver_load = loads.get(receiver_id) or _load_for(db, receiver)
                receiver_load.pop("tasks", None) if "tasks" in receiver_load else None
                capacities = receiver_load["capacity"]["effective_capacity_hours"]
                receiver_after = (
                    (receiver_load["weighted_load_hours"] + effective) / capacities * 100 if capacities > 0 else 999
                )
                if receiver_after > settings.WORKLOAD_TARGET_PERCENT:
                    continue
                score = (settings.WORKLOAD_TARGET_PERCENT - receiver_after) + (donor_entry["utilisation"] - donor_after)
                if best is None or score > best[0]:
                    best = (score, receiver_load, receiver)

            if best is None:
                continue
            score, receiver_load, receiver = best
            reasons = [
                (
                    f"{donor.full_name} is at {donor_entry['utilisation']}% utilisation "
                    f"({donor_entry['weighted_load_hours']}h weighted load across {donor_entry['open_tasks']} open tasks "
                    f"vs {donor_entry['capacity']['effective_capacity_hours']}h capacity over "
                    f"{overview['horizon_days']} days)."
                ),
                (
                    f"“{task.title}” is {Priority(task.priority).value} priority, "
                    f"due {task.due_date.isoformat()}, with {round(remaining, 1)}h remaining"
                    + (" (estimate assumed at 4h — no estimate set)" if assumed else "")
                    + (
                        f"; urgency factor ×{urgency} because it is "
                        + ("overdue" if task.due_date < today else "due within a week")
                        if urgency > 1.0
                        else ""
                    )
                    + "."
                ),
                (
                    f"{receiver.full_name} is at {receiver_load['utilisation']}% "
                    f"({receiver_load['weighted_load_hours']}h / {receiver_load['capacity']['effective_capacity_hours']}h) "
                    f"and would reach {round(receiver_after, 1)}% — inside the "
                    f"{settings.WORKLOAD_TARGET_PERCENT:.0f}% target."
                ),
                (
                    "Eligible because "
                    + ("they are on the same team as the task" if task.team_id else "they participate in the project")
                    + "; chosen as the best trade-off among "
                    + f"{len(_eligible_receiver_ids(db, task, donor.id))} eligible teammate(s)."
                ),
                f"After the move {donor.full_name} drops to {round(donor_after, 1)}% utilisation.",
            ]
            results.append(
                {
                    "id": f"{task.id}:{receiver.id}",
                    "task_id": task.id,
                    "task_title": task.title,
                    "task_status": task.status,
                    "priority": task.priority,
                    "due_date": task.due_date,
                    "remaining_hours": round(remaining, 1),
                    "weighted_hours": round(effective, 1),
                    "from_user_id": donor.id,
                    "from_user_name": donor.full_name,
                    "from_utilisation": donor_entry["utilisation"],
                    "from_utilisation_after": round(donor_after, 1),
                    "to_user_id": receiver.id,
                    "to_user_name": receiver.full_name,
                    "to_utilisation": receiver_load["utilisation"],
                    "to_utilisation_after": round(receiver_after, 1),
                    "score": round(score, 1),
                    "reasons": reasons,
                }
            )
            moved_any = True
            if len(results) >= limit:
                break
        if not moved_any:
            receiver_state = ", ".join(
                f"{e['full_name']} {e['utilisation']}%"
                for e in overview["entries"]
                if e["user_id"] != donor.id
            )
            results.append(
                {
                    "id": f"{donor.id}:none",
                    "task_id": None,
                    "task_title": None,
                    "task_status": None,
                    "priority": None,
                    "due_date": None,
                    "remaining_hours": None,
                    "weighted_hours": None,
                    "from_user_id": donor.id,
                    "from_user_name": donor.full_name,
                    "from_utilisation": donor_entry["utilisation"],
                    "from_utilisation_after": donor_entry["utilisation"],
                    "to_user_id": None,
                    "to_user_name": None,
                    "to_utilisation": None,
                    "to_utilisation_after": None,
                    "score": 0.0,
                    "reasons": [
                        f"{donor.full_name} is at {donor_entry['utilisation']}% but no teammate can absorb work "
                        f"without breaching the {settings.WORKLOAD_TARGET_PERCENT:.0f}% target.",
                        f"Current utilisation of everyone else: {receiver_state or 'no other assignees'}.",
                        "Escalate: consider extending the deadline, descoping, or adding capacity. "
                        "TeamPulse will not reassign work without a decision.",
                    ],
                }
            )
        if len(results) >= limit:
            break

    return {
        "generated_at": datetime.now(timezone.utc),
        "horizon_start": overview["horizon_start"],
        "horizon_end": overview["horizon_end"],
        "thresholds": overview["thresholds"],
        "entries": overview["entries"],
        "recommendations": results[:limit],
        "summary": {
            "overloaded_people": len(overloaded),
            "recommendations": len(results[:limit]),
            "actionable": sum(1 for r in results[:limit] if r["task_id"]),
            "needs_escalation": sum(1 for r in results[:limit] if not r["task_id"]),
        },
    }


def apply_recommendation(
    db: Session,
    *,
    actor: User,
    task_id: uuid.UUID,
    to_user_id: uuid.UUID,
    note: str | None = None,
    info=None,
) -> Task:
    """Explicit, human-approved reassignment. This is the only write path in this module."""
    task = db.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found")
    perms = Permissions(db, actor)
    perms.assert_can_view_task(task)
    if not perms.can_edit_task(task):
        raise PermissionDeniedError("Only planners can reassign tasks")
    if task.status == TaskStatus.COMPLETED:
        raise ValidationError("Completed tasks cannot be reassigned")

    receiver = db.get(User, to_user_id)
    if not receiver or receiver.organization_id != actor.organization_id:
        raise NotFoundError("Target user not found in your organization")
    if not receiver.is_active:
        raise ValidationError("Cannot assign work to a deactivated user")
    if to_user_id not in set(_eligible_receiver_ids(db, task, task.assignee_id or uuid.uuid4())):
        raise ValidationError(
            "The selected person is not eligible for this task (they must be a member of the task's team, "
            "or a participant of the project when no team is set)"
        )
    if task.assignee_id == to_user_id:
        raise ValidationError("This task is already assigned to that person")

    previous = db.get(User, task.assignee_id) if task.assignee_id else None
    task.assignee_id = to_user_id
    db.flush()

    log_activity(
        db,
        actor=actor,
        action="TASK_REASSIGNED",
        entity_type="task",
        entity_id=task.id,
        project_id=task.project_id,
        summary=(
            f"{actor.full_name} moved “{task.title}” from "
            f"{previous.full_name if previous else 'unassigned'} to {receiver.full_name}"
        ),
        old_value=previous.full_name if previous else None,
        new_value=receiver.full_name,
    )
    log_security_event(
        db,
        SecurityEventType.WORKLOAD_REASSIGNED,
        f"{actor.email} reassigned task {task.id} to {receiver.email}",
        actor=actor,
        ip_address=getattr(info, "ip", None),
        user_agent=getattr(info, "user_agent", None),
        metadata={
            "task_id": str(task.id),
            "from_user_id": str(previous.id) if previous else None,
            "to_user_id": str(receiver.id),
            "note": note,
        },
    )
    create_notifications(
        db,
        user_ids=[to_user_id] + ([previous.id] if previous else []),
        type_=NotificationType.WORKLOAD_REBALANCED,
        title=f"“{task.title[:60]}” reassigned",
        message=(
            f"{actor.full_name} moved this task to {receiver.full_name}"
            + (f": {note}" if note else " to balance workload.")
        ),
        link=f"/tasks?task={task.id}",
        project_id=task.project_id,
        exclude_user_id=actor.id,
    )
    broadcast_project_event(
        db,
        task.project_id,
        "task:reassigned",
        {
            "task_id": str(task.id),
            "assignee_id": str(to_user_id),
            "previous_assignee_id": str(previous.id) if previous else None,
        },
    )
    return task


# ---------------------------------------------------------------------------
# availability (time off)
# ---------------------------------------------------------------------------
def create_time_off(db: Session, *, actor: User, payload) -> UserTimeOff:
    target = db.get(User, payload.user_id)
    if not target or target.organization_id != actor.organization_id:
        raise NotFoundError("User not found in your organization")
    is_self = target.id == actor.id
    can_manage = actor.role.value in ("ADMIN", "PROJECT_MANAGER")
    if not is_self and not can_manage:
        raise PermissionDeniedError("You can only record availability for yourself")
    if payload.end_date < payload.start_date:
        raise ValidationError("end_date must be on or after start_date")
    window = UserTimeOff(
        user_id=target.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        hours_per_day=payload.hours_per_day,
        reason=payload.reason,
        status=TimeOffStatus.APPROVED if (is_self or can_manage) else TimeOffStatus.REQUESTED,
    )
    db.add(window)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="AVAILABILITY_RECORDED",
        entity_type="user",
        entity_id=target.id,
        summary=(
            f"{actor.full_name} recorded {payload.hours_per_day}h/day unavailable for {target.full_name} "
            f"({payload.start_date} → {payload.end_date})"
        ),
    )
    return window


def list_time_off(db: Session, *, actor: User, user_id: uuid.UUID | None = None) -> list[UserTimeOff]:
    target_id = user_id or actor.id
    target = db.get(User, target_id)
    if not target or target.organization_id != actor.organization_id:
        raise NotFoundError("User not found in your organization")
    if target_id != actor.id and actor.role.value not in ("ADMIN", "PROJECT_MANAGER", "TEAM_LEADER"):
        raise PermissionDeniedError("You cannot view another user's availability")
    return list(
        db.execute(
            select(UserTimeOff).where(UserTimeOff.user_id == target_id).order_by(UserTimeOff.start_date.desc())
        )
        .scalars()
        .all()
    )


def delete_time_off(db: Session, *, actor: User, time_off_id: uuid.UUID) -> None:
    window = db.get(UserTimeOff, time_off_id)
    if not window:
        raise NotFoundError("Availability window not found")
    if window.user_id != actor.id and actor.role.value not in ("ADMIN", "PROJECT_MANAGER"):
        raise PermissionDeniedError("You cannot modify another user's availability")
    db.delete(window)
    db.flush()
