"""Notification creation + real-time fan-out.

Recipients are always computed server-side from project relationships, so a user can never
receive a notification about data they are not authorized to read.
"""
from __future__ import annotations

import uuid
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import NotificationType
from app.models.notification import Notification
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.team import Team
from app.models.user import User
from app.websocket.broker import broker


def project_stakeholder_ids(db: Session, project_id: uuid.UUID) -> set[uuid.UUID]:
    """Manager + team leaders + team members + explicit project members + task assignees."""
    project = db.get(Project, project_id)
    ids: set[uuid.UUID] = set()
    if not project:
        return ids
    ids.add(project.manager_id)
    teams = list(db.execute(select(Team).where(Team.project_id == project_id)).scalars().all())
    from app.models.team import TeamMember

    for team in teams:
        if team.leader_id:
            ids.add(team.leader_id)
        for member_id in db.execute(
            select(TeamMember.user_id).where(TeamMember.team_id == team.id)
        ).scalars().all():
            ids.add(member_id)
    for member_id in db.execute(
        select(ProjectMember.user_id).where(ProjectMember.project_id == project_id)
    ).scalars().all():
        ids.add(member_id)
    for assignee_id in db.execute(
        select(Task.assignee_id).where(Task.project_id == project_id, Task.assignee_id.is_not(None))
    ).scalars().all():
        ids.add(assignee_id)
    return ids


def team_leadership_ids(db: Session, team_id: uuid.UUID) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    team = db.get(Team, team_id)
    if not team:
        return ids
    if team.leader_id:
        ids.add(team.leader_id)
    project = db.get(Project, team.project_id)
    if project:
        ids.add(project.manager_id)
    return ids


def create_notifications(
    db: Session,
    *,
    user_ids: Iterable[uuid.UUID],
    type_: NotificationType,
    title: str,
    message: str,
    link: str | None = None,
    project_id: uuid.UUID | None = None,
    exclude_user_id: uuid.UUID | None = None,
    publish: bool = True,
) -> list[Notification]:
    unique_ids = {uid for uid in user_ids if uid and uid != exclude_user_id}
    if not unique_ids:
        return []
    valid_ids = set(
        db.execute(
            select(User.id).where(User.id.in_(unique_ids), User.is_active.is_(True))
        ).scalars().all()
    )
    created: list[Notification] = []
    for user_id in valid_ids:
        notification = Notification(
            user_id=user_id,
            type=type_,
            title=title,
            message=message,
            link=link,
            project_id=project_id,
        )
        db.add(notification)
        created.append(notification)
    db.flush()

    if publish and created:
        event = {
            "event": "notification",
            "data": {
                "type": type_.value,
                "title": title,
                "message": message,
                "link": link,
                "project_id": str(project_id) if project_id else None,
                "created_at": created[0].created_at.isoformat() if created[0].created_at else None,
            },
        }
        broker.publish(list(valid_ids), event)
        broker.publish(list(valid_ids), {"event": "notifications:refresh", "data": {"unread_delta": 1}})
    return created


def broadcast_project_event(
    db: Session,
    project_id: uuid.UUID,
    event_name: str,
    payload: dict,
    *,
    extra_user_ids: Iterable[uuid.UUID] = (),
) -> None:
    """Push a real-time event to everyone who can see the project."""
    recipients = project_stakeholder_ids(db, project_id) | set(extra_user_ids)
    broker.publish(list(recipients), {"event": event_name, "data": payload})
