"""Analytics + dashboard aggregation. Every number is derived from PostgreSQL at request time."""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.blocker import Blocker
from app.models.enums import BlockerStatus, HealthStatus, Priority, ProjectStatus, TaskStatus, UserRole
from app.models.project import Project
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services import serializers
from app.services.access import Permissions
from app.services.health_service import evaluate_project
from app.services.progress_service import weighted_progress
from app.services.user_service import workload_entries

OPEN_TASK_STATUSES = [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.BLOCKED]


def _scoped_tasks(db: Session, actor: User, project_ids: list[uuid.UUID] | None, scope: str) -> list[Task]:
    stmt = select(Task)
    if project_ids is not None:
        stmt = stmt.where(Task.project_id.in_(project_ids or [uuid.uuid4()]))
    tasks = list(db.execute(stmt).scalars().all())
    if scope == "developer":
        tasks = [t for t in tasks if t.assignee_id == actor.id]
    return tasks


def _scoped_projects(db: Session, actor: User, project_id: uuid.UUID | None) -> list[Project]:
    perms = Permissions(db, actor)
    if project_id:
        project = db.get(Project, project_id)
        if not project:
            raise NotFoundError("Project not found")
        perms.assert_can_view_project(project)
        return [project]
    visible = perms.visible_project_ids()
    stmt = select(Project).where(Project.organization_id == actor.organization_id)
    if visible is not None:
        stmt = stmt.where(Project.id.in_(visible or [uuid.uuid4()]))
    return list(db.execute(stmt).scalars().all())


def resolve_scope(actor: User, requested: str | None) -> str:
    if requested and requested != "auto":
        return requested
    if actor.role == UserRole.ADMIN:
        return "admin"
    if actor.role == UserRole.PROJECT_MANAGER:
        return "manager"
    if actor.role == UserRole.TEAM_LEADER:
        return "leader"
    return "developer"


def completion_trend(tasks: list[Task], days: int = 30) -> list[dict]:
    today = date.today()
    start = today - timedelta(days=days - 1)
    created: Counter = Counter()
    completed: Counter = Counter()
    for task in tasks:
        created_at = task.created_at.date() if isinstance(task.created_at, datetime) else task.created_at
        if created_at and created_at >= start:
            created[created_at] += 1
        if task.completed_at:
            done_at = task.completed_at.date() if isinstance(task.completed_at, datetime) else task.completed_at
            if done_at >= start:
                completed[done_at] += 1
    points = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        points.append({"date": day.isoformat(), "created": created.get(day, 0), "completed": completed.get(day, 0)})
    return points


def _upcoming_deadlines(db: Session, tasks: list[Task], limit: int = 8) -> list[dict]:
    today = date.today()
    horizon = today + timedelta(days=settings.HEALTH_UPCOMING_DEADLINE_DAYS + 7)
    open_tasks = [t for t in tasks if t.status != TaskStatus.COMPLETED and today <= t.due_date <= horizon]
    open_tasks.sort(key=lambda t: t.due_date)
    project_names = {
        p.id: p.name
        for p in db.execute(
            select(Project).where(Project.id.in_({t.project_id for t in open_tasks} or {uuid.uuid4()}))
        ).scalars().all()
    }
    user_names = {
        u.id: u.full_name
        for u in db.execute(
            select(User).where(User.id.in_({t.assignee_id for t in open_tasks if t.assignee_id} or {uuid.uuid4()}))
        ).scalars().all()
    }
    return [
        {
            "task_id": t.id,
            "title": t.title,
            "project_name": project_names.get(t.project_id, ""),
            "due_date": t.due_date.isoformat(),
            "days_left": (t.due_date - today).days,
            "assignee": user_names.get(t.assignee_id) if t.assignee_id else None,
            "priority": t.priority.value,
            "status": t.status.value,
        }
        for t in open_tasks[:limit]
    ]


def _team_progress(db: Session, projects: list[Project]) -> list[dict]:
    project_ids = [p.id for p in projects]
    if not project_ids:
        return []
    teams = list(
        db.execute(select(Team).where(Team.project_id.in_(project_ids)).order_by(Team.name)).scalars().all()
    )
    if not teams:
        return []
    tasks = list(
        db.execute(select(Task).where(Task.team_id.in_([t.id for t in teams]))).scalars().all()
    )
    blockers = list(
        db.execute(
            select(Blocker).where(
                Blocker.task_id.in_([t.id for t in tasks] or [uuid.uuid4()]),
                Blocker.status.in_([BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]),
            )
        ).scalars().all()
    )
    blocker_counts = Counter(b.task_id for b in blockers)
    project_names = {p.id: p.name for p in projects}
    result = []
    for team in teams:
        team_tasks = [t for t in tasks if t.team_id == team.id]
        result.append(
            {
                "team_id": team.id,
                "team_name": team.name,
                "project_name": project_names.get(team.project_id, ""),
                "progress": weighted_progress(team_tasks),
                "task_count": len(team_tasks),
                "completed_tasks": sum(1 for t in team_tasks if t.status == TaskStatus.COMPLETED),
                "open_blockers": sum(blocker_counts.get(t.id, 0) for t in team_tasks),
            }
        )
    result.sort(key=lambda r: r["progress"])
    return result


def _member_progress(db: Session, projects: list[Project], scope: str, actor: User) -> list[dict]:
    project_ids = [p.id for p in projects]
    if not project_ids:
        return []
    tasks = list(
        db.execute(
            select(Task).where(Task.project_id.in_(project_ids), Task.assignee_id.is_not(None))
        ).scalars().all()
    )
    if scope == "developer":
        tasks = [t for t in tasks if t.assignee_id == actor.id]
    by_user: dict[uuid.UUID, list[Task]] = {}
    for task in tasks:
        by_user.setdefault(task.assignee_id, []).append(task)
    if not by_user:
        return []
    users = {
        u.id: u
        for u in db.execute(select(User).where(User.id.in_(list(by_user.keys())))).scalars().all()
    }
    today = date.today()
    result = []
    for user_id, user_tasks in by_user.items():
        user = users.get(user_id)
        if not user:
            continue
        open_tasks = [t for t in user_tasks if t.status != TaskStatus.COMPLETED]
        remaining_hours = sum(
            max(0.0, (t.estimated_hours or 0.0) * (1 - (t.progress or 0) / 100)) for t in open_tasks
        )
        overdue = [t for t in open_tasks if t.due_date < today]
        result.append(
            {
                "user_id": user.id,
                "full_name": user.full_name,
                "avatar_color": user.avatar_color,
                "progress": weighted_progress(user_tasks),
                "assigned_tasks": len(user_tasks),
                "completed_tasks": sum(1 for t in user_tasks if t.status == TaskStatus.COMPLETED),
                "overdue_tasks": len(overdue),
                "estimated_hours": round(remaining_hours, 1),
                "is_overloaded": (
                    remaining_hours > settings.WORKLOAD_OVERLOAD_HOURS
                    or len(open_tasks) > settings.WORKLOAD_OVERLOAD_TASKS
                ),
            }
        )
    result.sort(key=lambda r: r["progress"])
    return result


def dashboard(
    db: Session,
    *,
    actor: User,
    scope: str | None = None,
    project_id: uuid.UUID | None = None,
    days: int = 30,
) -> dict:
    resolved_scope = resolve_scope(actor, scope)
    projects = _scoped_projects(db, actor, project_id)
    project_ids = [p.id for p in projects]
    tasks = _scoped_tasks(db, actor, project_ids, resolved_scope)

    today = date.today()
    open_tasks = [t for t in tasks if t.status != TaskStatus.COMPLETED]
    overdue = [t for t in open_tasks if t.due_date < today]
    blockers = list(
        db.execute(
            select(Blocker).where(
                Blocker.project_id.in_(project_ids or [uuid.uuid4()]),
                Blocker.status.in_([BlockerStatus.OPEN, BlockerStatus.INVESTIGATING]),
            )
        ).scalars().all()
    )

    health_entries = [(p, evaluate_project(db, p)) for p in projects]
    at_risk = [
        {
            "id": p.id,
            "key": p.key,
            "name": p.name,
            "status": p.status.value,
            "progress": health["metrics"].get("progress", 0.0),
            "health": health,
        }
        for p, health in health_entries
        if health["status"] != HealthStatus.ON_TRACK.value
    ]
    at_risk.sort(key=lambda item: (item["health"]["status"] != HealthStatus.DELAYED.value, item["health"]["score"]))
    at_risk = at_risk[:8]

    completed_all = [t for t in tasks if t.status == TaskStatus.COMPLETED]
    distinct_assignees = {t.assignee_id for t in tasks if t.assignee_id}

    metrics: dict = {
        "total_projects": len(projects),
        "active_projects": sum(1 for p in projects if p.status == ProjectStatus.ACTIVE),
        "completed_projects": sum(1 for p in projects if p.status == ProjectStatus.COMPLETED),
        "planning_projects": sum(1 for p in projects if p.status == ProjectStatus.PLANNING),
        "projects_at_risk": len([1 for _, h in health_entries if h["status"] != HealthStatus.ON_TRACK.value]),
        "projects_delayed": len([1 for _, h in health_entries if h["status"] == HealthStatus.DELAYED.value]),
        "overall_progress": weighted_progress(tasks),
        "total_tasks": len(tasks),
        "completed_tasks": len(completed_all),
        "pending_tasks": sum(1 for t in tasks if t.status == TaskStatus.TODO),
        "in_progress_tasks": sum(1 for t in tasks if t.status == TaskStatus.IN_PROGRESS),
        "in_review_tasks": sum(1 for t in tasks if t.status == TaskStatus.IN_REVIEW),
        "blocked_tasks": sum(1 for t in tasks if t.status == TaskStatus.BLOCKED),
        "overdue_tasks": len(overdue),
        "open_blockers": len(blockers),
        "critical_blockers": sum(1 for b in blockers if b.severity == Priority.CRITICAL),
        "completion_rate": round(len(completed_all) / len(tasks) * 100, 1) if tasks else 0.0,
        "team_members": len(distinct_assignees),
        "upcoming_deadlines": len(
            [t for t in open_tasks if 0 <= (t.due_date - today).days <= settings.HEALTH_UPCOMING_DEADLINE_DAYS]
        ),
        "my_assigned_tasks": sum(1 for t in tasks if t.assignee_id == actor.id),
        "my_overdue_tasks": sum(1 for t in overdue if t.assignee_id == actor.id),
        "remaining_effort_hours": round(
            sum(max(0.0, (t.estimated_hours or 0.0) * (1 - (t.progress or 0) / 100)) for t in open_tasks), 1
        ),
    }

    team_rows = _team_progress(db, projects)
    if resolved_scope == "leader":
        led = set(Permissions(db, actor).led_team_ids())
        team_filtered = [row for row in team_rows if row["team_id"] in led]
        if team_filtered:
            team_rows = team_filtered
            metrics["team_members"] = len(
                {
                    tm.user_id
                    for tm in db.execute(select(TeamMember).where(TeamMember.team_id.in_(led))).scalars().all()
                }
            )

    member_rows = _member_progress(db, projects, resolved_scope, actor)

    from app.models.activity_log import ActivityLog

    activity_filter_project_ids = project_ids
    activity_rows = db.execute(
        select(ActivityLog)
        .where(
            ActivityLog.organization_id == actor.organization_id,
            ActivityLog.project_id.in_(activity_filter_project_ids or [uuid.uuid4()]),
        )
        .order_by(ActivityLog.created_at.desc())
        .limit(8)
    ).scalars().all()

    return {
        "scope": resolved_scope,
        "metrics": metrics,
        "task_status_breakdown": [
            {"key": status.value, "count": sum(1 for t in tasks if t.status == status)}
            for status in TaskStatus
        ],
        "priority_breakdown": [
            {"key": priority.value, "count": sum(1 for t in tasks if t.priority == priority)}
            for priority in Priority
        ],
        "project_status_breakdown": [
            {"key": status.value, "count": sum(1 for p in projects if p.status == status)}
            for status in ProjectStatus
        ],
        "completion_trend": completion_trend(tasks, days),
        "team_progress": team_rows,
        "member_progress": member_rows,
        "upcoming_deadlines": _upcoming_deadlines(db, tasks),
        "projects_at_risk": at_risk,
        "recent_activity": [serializers.activity_out(row) for row in activity_rows],
    }


def workload(db: Session, *, actor: User, project_id: uuid.UUID | None = None, team_id: uuid.UUID | None = None) -> dict:
    perms = Permissions(db, actor)
    user_ids: set[uuid.UUID] = set()

    if team_id:
        team = db.get(Team, team_id)
        if not team:
            raise NotFoundError("Team not found")
        project = db.get(Project, team.project_id)
        perms.assert_can_view_project(project)
        user_ids |= set(
            db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team_id)).scalars().all()
        )
        if team.leader_id:
            user_ids.add(team.leader_id)
    elif project_id:
        project = db.get(Project, project_id)
        if not project:
            raise NotFoundError("Project not found")
        perms.assert_can_view_project(project)
        user_ids.add(project.manager_id)
        team_ids = db.execute(select(Team.id).where(Team.project_id == project_id)).scalars().all()
        if team_ids:
            user_ids |= set(
                db.execute(
                    select(TeamMember.user_id).where(TeamMember.team_id.in_(team_ids))
                ).scalars().all()
            )
            user_ids |= set(
                db.execute(select(Team.leader_id).where(Team.id.in_(team_ids))).scalars().all()
            )
    else:
        visible = perms.visible_project_ids()
        stmt = select(Task.assignee_id).where(Task.assignee_id.is_not(None))
        if visible is not None:
            stmt = stmt.where(Task.project_id.in_(visible or [uuid.uuid4()]))
        if actor.role == UserRole.DEVELOPER:
            user_ids.add(actor.id)
        else:
            user_ids |= set(db.execute(stmt).scalars().all())

    users = list(
        db.execute(
            select(User).where(User.id.in_([u for u in user_ids if u] or [uuid.uuid4()]), User.is_active.is_(True))
        ).scalars().all()
    )
    entries = workload_entries(db, users)
    overloaded = sum(1 for e in entries if e["is_overloaded"])
    return {
        "threshold_hours": settings.WORKLOAD_OVERLOAD_HOURS,
        "threshold_tasks": settings.WORKLOAD_OVERLOAD_TASKS,
        "overloaded_count": overloaded,
        "entries": entries,
    }


def project_health_list(db: Session, *, actor: User) -> list[dict]:
    projects = _scoped_projects(db, actor, None)
    rows = []
    for project in projects:
        health = evaluate_project(db, project)
        rows.append(
            {
                "id": project.id,
                "key": project.key,
                "name": project.name,
                "status": project.status.value,
                "progress": health["metrics"].get("progress", 0.0),
                "health": health,
            }
        )
    order = {HealthStatus.DELAYED.value: 0, HealthStatus.AT_RISK.value: 1, HealthStatus.ON_TRACK.value: 2}
    rows.sort(key=lambda r: (order.get(r["health"]["status"], 3), r["health"]["score"]))
    return rows
