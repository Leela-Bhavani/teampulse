"""Blocker / issue tracking with notification fan-out."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.models.blocker import Blocker, BlockerComment
from app.models.enums import BlockerStatus, NotificationType, Priority
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.repositories.blocker_repo import BlockerRepository
from app.services import serializers
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import (
    broadcast_project_event,
    create_notifications,
    project_stakeholder_ids,
    team_leadership_ids,
)

OPEN_STATUSES = (BlockerStatus.OPEN, BlockerStatus.INVESTIGATING)


def create_blocker(db: Session, *, actor: User, payload) -> Blocker:
    project = db.get(Project, payload.project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)

    task = None
    if payload.task_id:
        task = db.get(Task, payload.task_id)
        if not task or task.project_id != project.id:
            raise ValidationError("The linked task does not belong to this project")
        Permissions(db, actor).assert_can_view_task(task)

    blocker = Blocker(
        project_id=project.id,
        task_id=payload.task_id,
        title=payload.title.strip(),
        description=payload.description,
        severity=payload.severity,
        status=BlockerStatus.OPEN,
        reported_by_id=actor.id,
    )
    db.add(blocker)
    db.flush()

    log_activity(
        db,
        actor=actor,
        action="BLOCKER_REPORTED",
        entity_type="blocker",
        entity_id=blocker.id,
        project_id=project.id,
        summary=f"{actor.full_name} reported a {blocker.severity.value} blocker: {blocker.title}",
        new_value=blocker.severity.value,
    )

    recipients = set(team_leadership_ids(db, task.team_id)) if task and task.team_id else set()
    recipients.add(project.manager_id)
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.BLOCKER_REPORTED,
        title=f"{blocker.severity.value.title()} blocker reported",
        message=f"{actor.full_name} reported \"{blocker.title}\" on {project.key}.",
        link=f"/blockers?blocker={blocker.id}",
        project_id=project.id,
        exclude_user_id=actor.id,
    )
    broadcast_project_event(
        db,
        project.id,
        "blocker:created",
        {
            "blocker_id": str(blocker.id),
            "project_id": str(project.id),
            "severity": blocker.severity.value,
            "title": blocker.title,
        },
    )
    return blocker


def get_blocker(db: Session, blocker_id: uuid.UUID, actor: User) -> Blocker:
    blocker = BlockerRepository(db).get_detail(blocker_id)
    if not blocker:
        raise NotFoundError("Blocker not found")
    project = db.get(Project, blocker.project_id)
    Permissions(db, actor).assert_can_view_project(project)
    return blocker


def list_blockers(db: Session, *, actor: User, filters: dict, page: int, page_size: int):
    perms = Permissions(db, actor)
    visible = perms.visible_project_ids()
    stmt = BlockerRepository(db).search(
        project_ids=visible,
        project_id=filters.get("project_id"),
        status=filters.get("status"),
        severity=filters.get("severity"),
        task_id=filters.get("task_id"),
    )
    if filters.get("open_only"):
        stmt = stmt.where(Blocker.status.in_(OPEN_STATUSES))
    repo = BlockerRepository(db)
    blockers, total = repo.paginate(stmt, page, page_size)

    projects = {
        p.id: p
        for p in db.execute(
            select(Project).where(Project.id.in_({b.project_id for b in blockers} or {uuid.uuid4()}))
        ).scalars().all()
    }
    tasks = {
        t.id: t
        for t in db.execute(
            select(Task).where(Task.id.in_({b.task_id for b in blockers if b.task_id} or {uuid.uuid4()}))
        ).scalars().all()
    }
    from sqlalchemy import func

    counts = dict(
        db.execute(
            select(BlockerComment.blocker_id, func.count(BlockerComment.id))
            .where(BlockerComment.blocker_id.in_([b.id for b in blockers] or [uuid.uuid4()]))
            .group_by(BlockerComment.blocker_id)
        ).all()
    )
    items = [
        serializers.blocker_out(
            blocker,
            project_name=projects[blocker.project_id].name if blocker.project_id in projects else "",
            task_title=tasks[blocker.task_id].title if blocker.task_id in tasks else None,
            comment_count=counts.get(blocker.id, 0),
        )
        for blocker in blockers
    ]
    return items, total


def update_blocker(db: Session, *, actor: User, blocker: Blocker, payload) -> Blocker:
    project = db.get(Project, blocker.project_id)
    perms = Permissions(db, actor)
    data = payload.model_dump(exclude_unset=True)

    can_manage = perms.can_manage_blocker(project)
    reporter = blocker.reported_by_id == actor.id
    if not can_manage and not reporter:
        # other contributors may only change the status of blockers they can see
        if set(data) - {"status"}:
            raise PermissionDeniedError("Only the reporter, team leader or project manager can edit this blocker")

    old_status = blocker.status
    for field, value in data.items():
        if field == "status":
            new_status = BlockerStatus(value)
            setattr(blocker, "status", new_status)
            if new_status == BlockerStatus.RESOLVED:
                blocker.resolved_by_id = actor.id
                blocker.resolved_by = actor
                blocker.resolved_at = datetime.now(timezone.utc)
            else:
                blocker.resolved_by_id = None
                blocker.resolved_by = None
                blocker.resolved_at = None
        else:
            setattr(blocker, field, value)
    db.flush()

    log_activity(
        db,
        actor=actor,
        action="BLOCKER_UPDATED",
        entity_type="blocker",
        entity_id=blocker.id,
        project_id=project.id,
        summary=f"{actor.full_name} updated blocker \"{blocker.title}\"",
        old_value=old_status.value,
        new_value=blocker.status.value,
    )

    if old_status != blocker.status and blocker.status == BlockerStatus.RESOLVED:
        log_activity(
            db,
            actor=actor,
            action="BLOCKER_RESOLVED",
            entity_type="blocker",
            entity_id=blocker.id,
            project_id=project.id,
            summary=f"{actor.full_name} resolved blocker \"{blocker.title}\"",
            old_value=old_status.value,
            new_value=blocker.status.value,
        )
        recipients = project_stakeholder_ids(db, project.id)
        create_notifications(
            db,
            user_ids=recipients,
            type_=NotificationType.BLOCKER_RESOLVED,
            title="Blocker resolved",
            message=f"{actor.full_name} resolved \"{blocker.title}\" on {project.key}.",
            link=f"/blockers?blocker={blocker.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )
    broadcast_project_event(
        db,
        project.id,
        "blocker:updated",
        {"blocker_id": str(blocker.id), "project_id": str(project.id), "status": blocker.status.value},
    )
    return blocker



def add_comment(db: Session, *, actor: User, blocker: Blocker, body: str) -> BlockerComment:
    project = db.get(Project, blocker.project_id)
    Permissions(db, actor).assert_can_view_project(project)
    comment = BlockerComment(blocker_id=blocker.id, author_id=actor.id, body=body.strip())
    db.add(comment)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="BLOCKER_COMMENT_ADDED",
        entity_type="blocker_comment",
        entity_id=comment.id,
        project_id=blocker.project_id,
        summary=f"{actor.full_name} commented on blocker \"{blocker.title}\"",
    )
    broadcast_project_event(
        db,
        blocker.project_id,
        "blocker:comment",
        {"blocker_id": str(blocker.id), "project_id": str(blocker.project_id)},
    )
    return comment


def comments(db: Session, blocker: Blocker) -> list[BlockerComment]:
    return list(BlockerRepository(db).comments(blocker.id))


def delete_blocker(db: Session, *, actor: User, blocker: Blocker) -> None:
    project = db.get(Project, blocker.project_id)
    perms = Permissions(db, actor)
    if not perms.can_manage_blocker(project) and blocker.reported_by_id != actor.id:
        raise ConflictError("You cannot delete this blocker")
    log_activity(
        db,
        actor=actor,
        action="BLOCKER_DELETED",
        entity_type="blocker",
        entity_id=blocker.id,
        project_id=blocker.project_id,
        summary=f"{actor.full_name} deleted blocker \"{blocker.title}\"",
    )
    db.delete(blocker)
    db.flush()
    broadcast_project_event(
        db, project.id, "blocker:deleted", {"project_id": str(project.id)}
    )
