"""Response serializers: convert ORM objects + aggregates into API payloads."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.blocker import Blocker
from app.models.enums import BlockerStatus, TaskStatus
from app.models.project import Project
from app.models.task import Task
from app.models.team import Team
from app.models.user import User
from app.services import stats_service
from app.services.health_service import evaluate_project


def user_brief(user: User | None) -> dict | None:
    if not user:
        return None
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role.value if hasattr(user.role, "value") else user.role,
        "avatar_color": user.avatar_color,
    }


def project_summary(db: Session, project: Project, *, aggregates: dict | None = None) -> dict:
    agg = aggregates if aggregates is not None else stats_service.task_aggregates(db, project_ids=[project.id]).get(project.id, {})
    blocker_agg = stats_service.blocker_aggregates(db, project_ids=[project.id]).get(project.id, {})
    teams = stats_service.team_counts(db, [project.id]).get(project.id, 0)
    health = evaluate_project(db, project)
    return {
        "id": project.id,
        "key": project.key,
        "name": project.name,
        "description": project.description,
        "status": project.status.value if hasattr(project.status, "value") else project.status,
        "priority": project.priority.value if hasattr(project.priority, "value") else project.priority,
        "start_date": project.start_date,
        "deadline": project.deadline,
        "manager": user_brief(project.manager),
        "progress": agg.get("progress", 0.0),
        "task_count": agg.get("task_count", 0),
        "completed_tasks": agg.get("completed_tasks", 0),
        "overdue_tasks": agg.get("overdue_tasks", 0),
        "open_blockers": blocker_agg.get("open", 0),
        "health_status": health["status"],
        "team_count": teams,
        "days_remaining": (project.deadline - date.today()).days,
        "created_at": project.created_at,
    }


def project_detail(db: Session, project: Project) -> dict:
    summary = project_summary(db, project)
    health = evaluate_project(db, project)
    summary["health"] = health
    summary["health_status"] = health["status"]
    summary["updated_at"] = project.updated_at
    return summary


def team_summary(db: Session, team: Team, *, aggregates: dict | None = None, member_count: int | None = None) -> dict:
    agg = aggregates if aggregates is not None else stats_service.task_aggregates(db, team_ids=[team.id]).get(team.id, {})
    blocker_agg = stats_service.blocker_aggregates(db, team_ids=[team.id]).get(team.id, {})
    if member_count is None:
        member_count = stats_service.team_member_counts(db, [team.id]).get(team.id, 0)
    return {
        "id": team.id,
        "project_id": team.project_id,
        "project_name": team.project.name if team.project else "",
        "name": team.name,
        "description": team.description,
        "leader": user_brief(team.leader),
        "member_count": member_count,
        "progress": agg.get("progress", 0.0),
        "task_count": agg.get("task_count", 0),
        "completed_tasks": agg.get("completed_tasks", 0),
        "open_blockers": blocker_agg.get("open", 0),
        "created_at": team.created_at,
    }


def task_out(
    task: Task,
    *,
    project_name: str = "",
    project_key: str = "",
    team_name: str | None = None,
    dependency_count: int = 0,
    blocked_by_count: int = 0,
    open_blockers: int = 0,
    today: date | None = None,
) -> dict:
    today = today or date.today()
    return {
        "id": task.id,
        "project_id": task.project_id,
        "project_name": project_name,
        "project_key": project_key,
        "team_id": task.team_id,
        "team_name": team_name,
        "title": task.title,
        "description": task.description,
        "assignee": user_brief(task.assignee),
        "created_by": user_brief(task.created_by),
        "priority": task.priority.value,
        "status": task.status.value,
        "start_date": task.start_date,
        "due_date": task.due_date,
        "estimated_hours": task.estimated_hours,
        "actual_hours": task.actual_hours,
        "progress": task.progress,
        "weight": task.weight,
        "position": task.position,
        "is_overdue": task.status != TaskStatus.COMPLETED and task.due_date < today,
        "dependency_count": dependency_count,
        "blocked_by_count": blocked_by_count,
        "open_blockers": open_blockers,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "completed_at": task.completed_at,
    }


def task_out_many(db: Session, tasks: Sequence[Task]) -> list[dict]:
    if not tasks:
        return []
    project_ids = {t.project_id for t in tasks}
    team_ids = {t.team_id for t in tasks if t.team_id}
    task_ids = [t.id for t in tasks]

    projects = {
        p.id: p
        for p in db.execute(
            select(Project).where(Project.id.in_(project_ids))
        ).scalars().all()
    }
    teams = {
        t.id: t
        for t in db.execute(
            select(Team).where(Team.id.in_(team_ids or {uuid.uuid4()}))
        ).scalars().all()
    }
    prereq_counts, dependent_counts = stats_service.task_dependency_counts(db, task_ids)
    open_blockers = stats_service.open_blocker_counts_by_task(db, task_ids)

    return [
        task_out(
            task,
            project_name=projects[task.project_id].name if task.project_id in projects else "",
            project_key=projects[task.project_id].key if task.project_id in projects else "",
            team_name=teams[task.team_id].name if task.team_id in teams else None,
            dependency_count=dependent_counts.get(task.id, 0),
            blocked_by_count=prereq_counts.get(task.id, 0),
            open_blockers=open_blockers.get(task.id, 0),
        )
        for task in tasks
    ]


def blocker_out(blocker: Blocker, *, project_name: str = "", task_title: str | None = None, comment_count: int = 0) -> dict:
    return {
        "id": blocker.id,
        "project_id": blocker.project_id,
        "project_name": project_name,
        "task_id": blocker.task_id,
        "task_title": task_title,
        "title": blocker.title,
        "description": blocker.description,
        "severity": blocker.severity.value,
        "status": blocker.status.value,
        "reported_by": user_brief(blocker.reported_by),
        "resolved_by": user_brief(blocker.resolved_by),
        "resolved_at": blocker.resolved_at,
        "created_at": blocker.created_at,
        "updated_at": blocker.updated_at,
        "comment_count": comment_count,
    }


def is_open_blocker(blocker: Blocker) -> bool:
    return blocker.status in (BlockerStatus.OPEN, BlockerStatus.INVESTIGATING)


def activity_out(entry) -> dict:
    return {
        "id": entry.id,
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "summary": entry.summary,
        "old_value": entry.old_value,
        "new_value": entry.new_value,
        "project_id": entry.project_id,
        "actor": user_brief(entry.actor),
        "created_at": entry.created_at,
    }
