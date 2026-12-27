"""User management (admin-only mutations) and workload computation."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import hash_password
from app.models.enums import Priority, TaskStatus, UserRole
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services.activity_service import log_activity
from app.services.progress_service import weighted_progress

OPEN_STATUSES = [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.BLOCKED]


def get_user(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if not user or user.organization_id != organization_id:
        raise NotFoundError("User not found")
    return user


def create_user(db: Session, *, actor: User, payload, organization_id: uuid.UUID) -> User:
    if actor.role != UserRole.ADMIN:
        raise PermissionDeniedError("Only administrators can create users")
    existing = db.execute(
        select(User).where(User.email == payload.email.lower(), User.organization_id == organization_id)
    ).scalars().first()
    if existing:
        raise ConflictError("A user with this email already exists in this organization")
    user = User(
        organization_id=organization_id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        job_title=payload.job_title,
        avatar_color="#4F46E5",
    )
    db.add(user)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="USER_CREATED",
        entity_type="user",
        entity_id=user.id,
        organization_id=organization_id,
        summary=f"{actor.full_name} added {user.full_name} as {user.role.value}",
        new_value=user.role.value,
    )
    return user


def update_user(db: Session, *, actor: User, user: User, payload) -> User:
    if actor.role != UserRole.ADMIN and actor.id != user.id:
        raise PermissionDeniedError("You can only edit your own profile")
    data = payload.model_dump(exclude_unset=True)
    if actor.role != UserRole.ADMIN:
        data.pop("role", None)
        data.pop("is_active", None)
    for field, value in data.items():
        setattr(user, field, value)
    db.flush()
    if data:
        log_activity(
            db,
            actor=actor,
            action="USER_UPDATED",
            entity_type="user",
            entity_id=user.id,
            organization_id=user.organization_id,
            summary=f"{actor.full_name} updated {user.full_name}",
            new_value=", ".join(f"{k}={v}" for k, v in data.items()),
        )
    return user


def deactivate_user(db: Session, *, actor: User, user: User) -> User:
    if actor.role != UserRole.ADMIN:
        raise PermissionDeniedError("Only administrators can deactivate users")
    if user.id == actor.id:
        raise ConflictError("You cannot deactivate your own account")
    user.is_active = False
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="USER_DEACTIVATED",
        entity_type="user",
        entity_id=user.id,
        organization_id=user.organization_id,
        summary=f"{actor.full_name} deactivated {user.full_name}",
        old_value="active",
        new_value="inactive",
    )
    return user


def workload_for_user(db: Session, user: User) -> dict:
    tasks = list(
        db.execute(select(Task).where(Task.assignee_id == user.id)).scalars().all()
    )
    today = date.today()
    open_tasks = [t for t in tasks if t.status != TaskStatus.COMPLETED]
    pending = [t for t in tasks if t.status == TaskStatus.TODO]
    in_progress = [t for t in tasks if t.status == TaskStatus.IN_PROGRESS]
    overdue = [t for t in open_tasks if t.due_date < today]
    completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
    remaining_hours = sum(
        max(0.0, (t.estimated_hours or 0.0) * (1 - (t.progress or 0) / 100)) for t in open_tasks
    )
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "avatar_color": user.avatar_color,
        "assigned_tasks": len(tasks),
        "pending_tasks": len(pending),
        "in_progress_tasks": len(in_progress),
        "overdue_tasks": len(overdue),
        "completed_tasks": len(completed),
        "estimated_hours": round(sum(t.estimated_hours or 0.0 for t in open_tasks), 1),
        "remaining_hours": round(remaining_hours, 1),
        "progress": weighted_progress(tasks),
        "is_overloaded": (
            remaining_hours > settings.WORKLOAD_OVERLOAD_HOURS
            or len(open_tasks) > settings.WORKLOAD_OVERLOAD_TASKS
            or len(overdue) >= 3
        ),
    }


def team_names_for_user(db: Session, user_id: uuid.UUID) -> list[str]:
    rows = db.execute(
        select(Team.name).join(TeamMember, TeamMember.team_id == Team.id).where(TeamMember.user_id == user_id)
    ).scalars().all()
    return list(rows)


def workload_entries(db: Session, users: list[User]) -> list[dict]:
    entries = []
    for user in users:
        entry = workload_for_user(db, user)
        entry["role"] = user.role.value
        entry["team_names"] = team_names_for_user(db, user.id)
        entries.append(entry)
    entries.sort(key=lambda e: (-e["remaining_hours"], -e["assigned_tasks"]))
    return entries
