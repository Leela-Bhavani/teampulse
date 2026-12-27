"""Task management: CRUD, Kanban moves, status/progress rules, comments, dependencies."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.models.enums import NotificationType, TaskStatus, UserRole
from app.models.project import Project
from app.models.task import Task, TaskComment
from app.models.team import Team
from app.models.user import User
from app.repositories.project_repo import ProjectRepository
from app.repositories.task_repo import TaskRepository
from app.repositories.team_repo import TeamRepository
from app.schemas.common import PageParams
from app.services import dependency_service, serializers, stats_service
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import (
    broadcast_project_event,
    create_notifications,
    project_stakeholder_ids,
    team_leadership_ids,
)

ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.TODO: {TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED, TaskStatus.COMPLETED, TaskStatus.IN_REVIEW},
    TaskStatus.IN_PROGRESS: {TaskStatus.TODO, TaskStatus.IN_REVIEW, TaskStatus.BLOCKED, TaskStatus.COMPLETED},
    TaskStatus.IN_REVIEW: {TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED, TaskStatus.BLOCKED, TaskStatus.TODO},
    TaskStatus.BLOCKED: {TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.COMPLETED},
    TaskStatus.COMPLETED: {TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.TODO},
}


def _resolve_team(db: Session, team_id: uuid.UUID | None, project_id: uuid.UUID) -> Team | None:
    if not team_id:
        return None
    team = db.get(Team, team_id)
    if not team or team.project_id != project_id:
        raise ValidationError("The selected team does not belong to this project")
    return team


def _validate_assignee(db: Session, assignee_id: uuid.UUID | None, project: Project, team: Team | None) -> User | None:
    if not assignee_id:
        return None
    user = db.get(User, assignee_id)
    if not user or user.organization_id != project.organization_id:
        raise ValidationError("Selected assignee does not exist in your organization")
    if not user.is_active:
        raise ValidationError("Cannot assign tasks to a deactivated user")
    if team:
        team_repo = TeamRepository(db)
        if not team_repo.is_member(team.id, user.id) and team.leader_id != user.id:
            raise ValidationError("The assignee must be a member of the selected team")
    return user


def create_task(db: Session, *, actor: User, payload) -> Task:
    project = db.get(Project, payload.project_id)
    if not project:
        raise NotFoundError("Project not found")
    perms = Permissions(db, actor)
    perms.assert_can_view_project(project)
    if not (perms.can_manage_project(project) or perms._leads_team_in_project(project.id)):
        raise PermissionDeniedError("Only the project manager, a team leader or an administrator can create tasks")

    if payload.due_date < payload.start_date:
        raise ValidationError("due_date must be on or after start_date")
    if payload.due_date > project.deadline:
        raise ValidationError(
            f"Task due date cannot be after the project deadline ({project.deadline.isoformat()})"
        )

    team = _resolve_team(db, payload.team_id, project.id)
    _validate_assignee(db, payload.assignee_id, project, team)

    task = Task(
        project_id=project.id,
        team_id=payload.team_id,
        title=payload.title.strip(),
        description=payload.description,
        assignee_id=payload.assignee_id,
        created_by_id=actor.id,
        priority=payload.priority,
        status=payload.status,
        start_date=payload.start_date,
        due_date=payload.due_date,
        estimated_hours=payload.estimated_hours,
        actual_hours=payload.actual_hours,
        progress=100 if payload.status == TaskStatus.COMPLETED else payload.progress,
        weight=payload.weight,
        position=_next_position(db, project.id, payload.status),
        completed_at=datetime.now(timezone.utc) if payload.status == TaskStatus.COMPLETED else None,
    )
    db.add(task)
    db.flush()

    if payload.assignee_id:
        ProjectRepository(db).add_member(project.id, payload.assignee_id)
        create_notifications(
            db,
            user_ids=[payload.assignee_id],
            type_=NotificationType.TASK_ASSIGNED,
            title="New task assigned",
            message=f"{actor.full_name} assigned you \"{task.title}\" in {project.key}.",
            link=f"/tasks?task={task.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )

    log_activity(
        db,
        actor=actor,
        action="TASK_CREATED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=f"{actor.full_name} created task \"{task.title}\"",
        new_value=task.status.value,
    )
    broadcast_project_event(
        db,
        project.id,
        "task:created",
        {"task_id": str(task.id), "project_id": str(project.id), "status": task.status.value},
    )
    return task



def _next_position(db: Session, project_id: uuid.UUID, status: TaskStatus) -> int:
    tasks = db.execute(
        select(Task).where(Task.project_id == project_id, Task.status == status)
    ).scalars().all()
    return (max((t.position for t in tasks), default=0)) + 1


def get_task(db: Session, task_id: uuid.UUID, actor: User) -> Task:
    task = TaskRepository(db).get_detail(task_id)
    if not task:
        raise NotFoundError("Task not found")
    Permissions(db, actor).assert_can_view_task(task)
    return task


def list_tasks(db: Session, *, actor: User, filters: dict, page: int = 1, page_size: int = 50):
    perms = Permissions(db, actor)
    visible = perms.visible_project_ids()
    repository = TaskRepository(db)
    stmt = repository.search(
        project_ids=visible,
        project_id=filters.get("project_id"),
        team_id=filters.get("team_id"),
        assignee_id=filters.get("assignee_id"),
        status=filters.get("status"),
        priority=filters.get("priority"),
        q=filters.get("q"),
        overdue_only=filters.get("overdue_only", False),
        due_before=filters.get("due_before"),
        sort_by=filters.get("sort_by", "created_at"),
        sort_dir=filters.get("sort_dir", "desc"),
    )
    if filters.get("mine"):
        stmt = stmt.where(Task.assignee_id == actor.id)
    tasks, total = repository.paginate(stmt, page, page_size)
    return serializers.task_out_many(db, list(tasks)), total


def board(db: Session, *, actor: User, project_id: uuid.UUID, team_id: uuid.UUID | None = None) -> dict:
    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    repository = TaskRepository(db)
    tasks = list(repository.board(project_id, team_id))
    serialized = serializers.task_out_many(db, tasks)
    columns = {status.value: [] for status in TaskStatus}
    for item in serialized:
        columns[item["status"]].append(item)
    for column in columns.values():
        column.sort(key=lambda t: (t["position"], str(t["created_at"])))
    return {"project_id": project_id, "columns": columns}


def update_task(db: Session, *, actor: User, task: Task, payload) -> Task:
    perms = Permissions(db, actor)
    data = payload.model_dump(exclude_unset=True)

    # assignees may update only their own status/progress
    assignee_only_fields = {"status", "progress", "actual_hours"}
    if not perms.can_edit_task(task):
        if task.assignee_id != actor.id:
            raise PermissionDeniedError("You cannot modify this task")
        if set(data) - assignee_only_fields:
            raise PermissionDeniedError("You can only update the status, progress or logged effort of your own task")

    start = data.get("start_date", task.start_date)
    due = data.get("due_date", task.due_date)
    if due < start:
        raise ValidationError("due_date must be on or after start_date")

    project = db.get(Project, task.project_id)
    if "team_id" in data:
        _resolve_team(db, data["team_id"], task.project_id)
    if "assignee_id" in data:
        team = db.get(Team, data["team_id"]) if data.get("team_id") else (
            db.get(Team, task.team_id) if task.team_id else None
        )
        _validate_assignee(db, data["assignee_id"], project, team)

    old_status = task.status
    old_assignee = task.assignee_id
    deadline_changed = "due_date" in data and data["due_date"] != task.due_date

    for field, value in data.items():
        if field == "status" and value is not None:
            _assert_transition(old_status, TaskStatus(value))
            task.status = TaskStatus(value)
            if task.status == TaskStatus.COMPLETED:
                task.progress = 100
                task.completed_at = datetime.now(timezone.utc)
            elif old_status == TaskStatus.COMPLETED:
                task.completed_at = None
        elif field == "progress" and value is not None:
            task.progress = value
            if value == 100 and task.status != TaskStatus.COMPLETED and perms.can_edit_task(task):
                task.status = TaskStatus.COMPLETED
                task.completed_at = datetime.now(timezone.utc)
        else:
            setattr(task, field, value)

    db.flush()

    if "assignee_id" in data and data["assignee_id"] and data["assignee_id"] != old_assignee:
        ProjectRepository(db).add_member(project.id, data["assignee_id"])
        create_notifications(
            db,
            user_ids=[data["assignee_id"]],
            type_=NotificationType.TASK_ASSIGNED,
            title="Task reassigned to you",
            message=f"{actor.full_name} assigned you \"{task.title}\" in {project.key}.",
            link=f"/tasks?task={task.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )
        log_activity(
            db,
            actor=actor,
            action="TASK_ASSIGNED",
            entity_type="task",
            entity_id=task.id,
            project_id=project.id,
            summary=f"{actor.full_name} reassigned \"{task.title}\"",
            old_value=str(old_assignee) if old_assignee else None,
            new_value=str(task.assignee_id),
        )

    if task.status != old_status:
        _after_status_change(db, actor=actor, task=task, project=project, old_status=old_status)

    if deadline_changed:
        log_activity(
            db,
            actor=actor,
            action="TASK_DEADLINE_CHANGED",
            entity_type="task",
            entity_id=task.id,
            project_id=project.id,
            summary=f"{actor.full_name} changed the deadline of \"{task.title}\"",
            new_value=task.due_date.isoformat(),
        )
        _flag_dependency_risk(db, actor=actor, task=task, project=project)

    log_activity(
        db,
        actor=actor,
        action="TASK_UPDATED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=f"{actor.full_name} updated \"{task.title}\"",
        new_value=", ".join(sorted(data.keys())),
    )
    broadcast_project_event(
        db,
        project.id,
        "task:updated",
        {"task_id": str(task.id), "project_id": str(project.id), "status": task.status.value},
    )
    return task



def _assert_transition(old: TaskStatus, new: TaskStatus) -> None:
    if old == new:
        return
    if new not in ALLOWED_TRANSITIONS[old]:
        raise ConflictError(f"Invalid status transition: {old.value} -> {new.value}")


def _after_status_change(db: Session, *, actor: User, task: Task, project: Project, old_status: TaskStatus) -> None:
    log_activity(
        db,
        actor=actor,
        action="TASK_COMPLETED" if task.status == TaskStatus.COMPLETED else "TASK_STATUS_CHANGED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=(
            f"{actor.full_name} completed \"{task.title}\""
            if task.status == TaskStatus.COMPLETED
            else f"{actor.full_name} moved \"{task.title}\" from {old_status.value} to {task.status.value}"
        ),
        old_value=old_status.value,
        new_value=task.status.value,
    )

    if task.status == TaskStatus.COMPLETED:
        recipients = set(team_leadership_ids(db, task.team_id) if task.team_id else set())
        recipients.add(project.manager_id)
        create_notifications(
            db,
            user_ids=recipients,
            type_=NotificationType.TASK_COMPLETED,
            title="Task completed",
            message=f"{actor.full_name} completed \"{task.title}\" in {project.key}.",
            link=f"/tasks?task={task.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )
    if task.status == TaskStatus.BLOCKED:
        create_notifications(
            db,
            user_ids=project_stakeholder_ids(db, project.id),
            type_=NotificationType.BLOCKER_REPORTED,
            title="Task blocked",
            message=f"\"{task.title}\" in {project.key} was marked as blocked by {actor.full_name}.",
            link=f"/tasks?task={task.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )

    if task.status == TaskStatus.COMPLETED:
        _notify_dependents_unblocked(db, actor=actor, task=task, project=project)


def _flag_dependency_risk(db: Session, *, actor: User, task: Task, project: Project) -> None:
    """When a prerequisite slips, tell the owners of dependent tasks that they may be delayed."""
    dependents = list(TaskRepository(db).dependents(task.id))
    if not dependents:
        return
    dependent_ids = [row.task_id for row in dependents]
    dependent_tasks = list(
        db.execute(select(Task).where(Task.id.in_(dependent_ids))).scalars().all()
    )
    owner_ids = {t.assignee_id for t in dependent_tasks if t.assignee_id}
    create_notifications(
        db,
        user_ids=owner_ids | {project.manager_id},
        type_=NotificationType.DEPENDENCY_DELAYED,
        title="Dependency at risk",
        message=(
            f"\"{task.title}\" is now due {task.due_date.isoformat()}, which may delay "
            f"{len(dependent_tasks)} dependent task(s) in {project.key}."
        ),
        link=f"/tasks?task={task.id}",
        project_id=project.id,
        exclude_user_id=actor.id,
    )


def _notify_dependents_unblocked(db: Session, *, actor: User, task: Task, project: Project) -> None:
    dependents = list(TaskRepository(db).dependents(task.id))
    if not dependents:
        return
    dependent_ids = [row.task_id for row in dependents]
    dependent_tasks = list(db.execute(select(Task).where(Task.id.in_(dependent_ids))).scalars().all())
    owner_ids = {t.assignee_id for t in dependent_tasks if t.assignee_id}
    if owner_ids:
        create_notifications(
            db,
            user_ids=owner_ids,
            type_=NotificationType.DEPENDENCY_DELAYED,
            title="Prerequisite completed",
            message=f"\"{task.title}\" is complete - your dependent task can proceed.",
            link=f"/tasks?task={task.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )


def update_status(db: Session, *, actor: User, task: Task, status: TaskStatus, progress: int | None = None) -> Task:
    perms = Permissions(db, actor)
    perms.assert_can_update_task_progress(task)
    _assert_transition(task.status, status)
    old_status = task.status

    if status == TaskStatus.COMPLETED:
        task.progress = 100
        task.completed_at = datetime.now(timezone.utc)
    elif old_status == TaskStatus.COMPLETED and status != TaskStatus.COMPLETED:
        task.completed_at = None
        if progress is None and task.progress == 100:
            task.progress = 90
    if progress is not None:
        task.progress = progress
    task.status = status
    db.flush()

    project = db.get(Project, task.project_id)
    _after_status_change(db, actor=actor, task=task, project=project, old_status=old_status)
    broadcast_project_event(
        db,
        project.id,
        "task:moved",
        {
            "task_id": str(task.id),
            "project_id": str(project.id),
            "status": task.status.value,
            "progress": task.progress,
        },
    )
    return task


def move_task(db: Session, *, actor: User, task: Task, status: TaskStatus, position: int) -> Task:
    """Kanban drag & drop: persist both the column (status) and the ordering."""
    perms = Permissions(db, actor)
    perms.assert_can_update_task_progress(task)
    _assert_transition(task.status, status)
    old_status = task.status

    siblings = list(
        db.execute(
            select(Task)
            .where(Task.project_id == task.project_id, Task.status == status, Task.id != task.id)
            .order_by(Task.position, Task.created_at)
        ).scalars().all()
    )
    task.status = status
    task.position = max(0, position)
    if status == TaskStatus.COMPLETED:
        task.progress = 100
        task.completed_at = datetime.now(timezone.utc)
    elif old_status == TaskStatus.COMPLETED:
        task.completed_at = None
        if task.progress == 100:
            task.progress = 90
    for index, sibling in enumerate(siblings):
        sibling.position = index + (1 if index >= position else 0)
    db.flush()

    project = db.get(Project, task.project_id)
    if old_status != status:
        _after_status_change(db, actor=actor, task=task, project=project, old_status=old_status)
    log_activity(
        db,
        actor=actor,
        action="TASK_MOVED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=f"{actor.full_name} moved \"{task.title}\" to {status.value}",
        old_value=old_status.value,
        new_value=status.value,
    )
    broadcast_project_event(
        db,
        project.id,
        "task:moved",
        {"task_id": str(task.id), "project_id": str(project.id), "status": status.value, "position": task.position},
    )
    return task


def update_progress(db: Session, *, actor: User, task: Task, progress: int) -> Task:
    perms = Permissions(db, actor)
    perms.assert_can_update_task_progress(task)
    task.progress = progress
    if progress == 100 and task.status != TaskStatus.COMPLETED:
        _assert_transition(task.status, TaskStatus.COMPLETED)
        old_status = task.status
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.now(timezone.utc)
        project = db.get(Project, task.project_id)
        _after_status_change(db, actor=actor, task=task, project=project, old_status=old_status)
    db.flush()
    project = db.get(Project, task.project_id)
    log_activity(
        db,
        actor=actor,
        action="TASK_PROGRESS_UPDATED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=f"{actor.full_name} set progress of \"{task.title}\" to {progress}%",
        new_value=f"{progress}%",
    )
    broadcast_project_event(
        db,
        project.id,
        "task:updated",
        {"task_id": str(task.id), "project_id": str(project.id), "progress": progress},
    )
    return task


def delete_task(db: Session, *, actor: User, task: Task) -> None:
    perms = Permissions(db, actor)
    perms.assert_can_edit_task(task)
    project = db.get(Project, task.project_id)
    dependent_rows = list(TaskRepository(db).dependents(task.id))
    if dependent_rows:
        raise ConflictError(
            f"This task is a prerequisite for {len(dependent_rows)} other task(s). "
            "Remove those dependencies before deleting it."
        )
    log_activity(
        db,
        actor=actor,
        action="TASK_DELETED",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        summary=f"{actor.full_name} deleted task \"{task.title}\"",
    )
    db.delete(task)
    db.flush()
    broadcast_project_event(db, project.id, "task:deleted", {"task_id": str(task.id), "project_id": str(project.id)})


def add_comment(db: Session, *, actor: User, task: Task, body: str) -> TaskComment:
    perms = Permissions(db, actor)
    perms.assert_can_view_task(task)
    comment = TaskComment(task_id=task.id, author_id=actor.id, body=body.strip())
    db.add(comment)
    db.flush()
    project = db.get(Project, task.project_id)
    log_activity(
        db,
        actor=actor,
        action="COMMENT_ADDED",
        entity_type="task_comment",
        entity_id=comment.id,
        project_id=project.id,
        summary=f"{actor.full_name} commented on \"{task.title}\"",
    )
    recipients = set(project_stakeholder_ids(db, project.id))
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.COMMENT_ADDED,
        title="New comment",
        message=f"{actor.full_name} commented on \"{task.title}\" in {project.key}.",
        link=f"/tasks?task={task.id}",
        project_id=project.id,
        exclude_user_id=actor.id,
    )
    broadcast_project_event(
        db,
        project.id,
        "task:comment",
        {"task_id": str(task.id), "project_id": str(project.id), "comment_id": str(comment.id)},
    )
    return comment


def list_comments(db: Session, task: Task) -> list[TaskComment]:
    return list(
        db.execute(
            select(TaskComment).where(TaskComment.task_id == task.id).order_by(TaskComment.created_at)
        ).scalars().all()
    )


def dependencies_for(db: Session, task: Task) -> dict:
    return dependency_service.task_graph(db, task)


def add_dependency(db: Session, *, actor: User, task: Task, prerequisite_id: uuid.UUID):
    perms = Permissions(db, actor)
    perms.assert_can_edit_task(task)
    prerequisite = db.get(Task, prerequisite_id)
    if not prerequisite:
        raise NotFoundError("Prerequisite task not found")
    perms.assert_can_view_task(prerequisite)
    dependency = dependency_service.add_dependency(db, task=task, prerequisite=prerequisite, actor=actor)
    project = db.get(Project, task.project_id)
    broadcast_project_event(
        db, project.id, "task:dependency", {"task_id": str(task.id), "project_id": str(project.id)}
    )
    return dependency


def remove_dependency(db: Session, *, actor: User, task: Task, dependency_id: uuid.UUID) -> None:
    perms = Permissions(db, actor)
    perms.assert_can_edit_task(task)
    from app.models.task import TaskDependency

    dependency = db.get(TaskDependency, dependency_id)
    if not dependency or dependency.task_id != task.id:
        raise NotFoundError("Dependency not found for this task")
    dependency_service.remove_dependency(db, dependency=dependency, actor=actor)
