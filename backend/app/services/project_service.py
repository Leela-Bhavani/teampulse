"""Project lifecycle: create / update / delete / list / milestones."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.models.enums import MilestoneStatus, NotificationType, ProjectStatus, UserRole
from app.models.milestone import ProjectMilestone
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.repositories.project_repo import ProjectRepository
from app.schemas.common import PageParams
from app.services import serializers, stats_service
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import broadcast_project_event, create_notifications


def create_project(db: Session, *, actor: User, payload) -> Project:
    perms = Permissions(db, actor)
    if actor.role not in (UserRole.ADMIN, UserRole.PROJECT_MANAGER):
        raise PermissionDeniedError("Only administrators and project managers can create projects")

    repo = ProjectRepository(db)
    if repo.key_exists(actor.organization_id, payload.key):
        raise ConflictError(f"A project with key {payload.key} already exists")

    manager_id = payload.manager_id or actor.id
    manager = db.get(User, manager_id)
    if not manager or manager.organization_id != actor.organization_id:
        raise ValidationError("Selected project manager does not belong to your organization")
    if manager.role not in (UserRole.PROJECT_MANAGER, UserRole.ADMIN):
        raise ValidationError("Projects must be owned by a project manager or administrator")
    if actor.role == UserRole.PROJECT_MANAGER and manager_id != actor.id:
        raise PermissionDeniedError("Project managers can only assign themselves as the project manager")
    if actor.role == UserRole.ADMIN and payload.manager_id:
        pass  # admins may assign any manager in the org
    _ = perms

    project = Project(
        organization_id=actor.organization_id,
        key=payload.key,
        name=payload.name.strip(),
        description=payload.description,
        manager_id=manager_id,
        start_date=payload.start_date,
        deadline=payload.deadline,
        priority=payload.priority,
        status=payload.status,
    )
    db.add(project)
    db.flush()
    repo.add_member(project.id, manager_id)
    log_activity(
        db,
        actor=actor,
        action="PROJECT_CREATED",
        entity_type="project",
        entity_id=project.id,
        project_id=project.id,
        summary=f"{actor.full_name} created project {project.key} - {project.name}",
        new_value=project.status.value,
    )
    return project


def get_project(db: Session, project_id: uuid.UUID, actor: User) -> Project:
    project = ProjectRepository(db).get_with_manager(project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    return project


def list_projects(
    db: Session,
    *,
    actor: User,
    q: str | None = None,
    status: list[str] | None = None,
    priority: list[str] | None = None,
    manager_id: uuid.UUID | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 20,
    all_results: bool = False,
):
    perms = Permissions(db, actor)
    stmt = ProjectRepository(db).org_projects(actor.organization_id)
    visible = perms.visible_project_ids()
    if visible is not None:
        stmt = stmt.where(Project.id.in_(visible or [uuid.uuid4()]))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(Project.name.ilike(like), Project.key.ilike(like), Project.description.ilike(like))
        )
    if status:
        stmt = stmt.where(Project.status.in_(status))
    if priority:
        stmt = stmt.where(Project.priority.in_(priority))
    if manager_id:
        stmt = stmt.where(Project.manager_id == manager_id)

    sort_columns = {"created_at": Project.created_at, "deadline": Project.deadline, "name": Project.name,
                    "priority": Project.priority, "status": Project.status, "start_date": Project.start_date}
    column = sort_columns.get(sort_by, Project.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())

    if all_results:
        projects = list(db.execute(stmt).scalars().unique().all())
        total = len(projects)
    else:
        projects, total = ProjectRepository(db).paginate(stmt, page, page_size)

    aggregates = stats_service.task_aggregates(db, project_ids=[p.id for p in projects])
    items = [serializers.project_summary(db, p, aggregates=aggregates.get(p.id, {})) for p in projects]
    return items, total


def update_project(db: Session, *, actor: User, project: Project, payload) -> Project:
    Permissions(db, actor).assert_can_manage_project(project)
    data = payload.model_dump(exclude_unset=True)

    if "manager_id" in data and data["manager_id"]:
        if actor.role != UserRole.ADMIN:
            raise PermissionDeniedError("Only administrators can reassign the project manager")
        manager = db.get(User, data["manager_id"])
        if not manager or manager.organization_id != project.organization_id:
            raise ValidationError("Selected project manager does not belong to your organization")
    start = data.get("start_date", project.start_date)
    deadline = data.get("deadline", project.deadline)
    if deadline < start:
        raise ValidationError("deadline must be on or after start_date")

    previous_status = project.status
    for field, value in data.items():
        setattr(project, field, value)
    if project.status == ProjectStatus.COMPLETED and previous_status != ProjectStatus.COMPLETED:
        project.status = ProjectStatus.COMPLETED
    db.flush()

    log_activity(
        db,
        actor=actor,
        action="PROJECT_UPDATED",
        entity_type="project",
        entity_id=project.id,
        project_id=project.id,
        summary=f"{actor.full_name} updated project {project.key}",
        old_value=previous_status.value,
        new_value=project.status.value if project.status in ProjectStatus.__members__.values() else str(project.status),
    )
    if previous_status != project.status:
        from app.services.notification_service import project_stakeholder_ids

        create_notifications(
            db,
            user_ids=project_stakeholder_ids(db, project.id),
            type_=NotificationType.PROJECT_STATUS_CHANGED,
            title=f"{project.key} status changed",
            message=f"{actor.full_name} moved {project.name} from {previous_status.value} to {project.status.value}.",
            link=f"/projects/{project.id}",
            project_id=project.id,
            exclude_user_id=actor.id,
        )
        log_activity(
            db,
            actor=actor,
            action="PROJECT_STATUS_CHANGED",
            entity_type="project",
            entity_id=project.id,
            project_id=project.id,
            summary=f"Project status changed {previous_status.value} -> {project.status.value}",
            old_value=previous_status.value,
            new_value=project.status.value,
        )
        broadcast_project_event(
            db,
            project.id,
            "project:updated",
            {"project_id": str(project.id), "status": project.status.value},
        )
    return project


def delete_project(db: Session, *, actor: User, project: Project) -> None:
    """Hard delete, guarded by explicit dependency handling.

    Tasks, teams, blockers, milestones and dependencies cascade. Completed projects must be
    archived (status change) rather than deleted, mirroring enterprise tooling behaviour.
    """
    perms = Permissions(db, actor)
    perms.assert_can_manage_project(project)
    if actor.role == UserRole.TEAM_LEADER:
        raise PermissionDeniedError("Team leaders cannot delete projects")
    if project.status == ProjectStatus.COMPLETED:
        raise ConflictError("Completed projects cannot be deleted - set the status to Cancelled to archive it")
    task_count = db.execute(select(Task).where(Task.project_id == project.id)).scalars().all()
    log_activity(
        db,
        actor=actor,
        action="PROJECT_DELETED",
        entity_type="project",
        entity_id=project.id,
        organization_id=project.organization_id,
        summary=f"{actor.full_name} deleted project {project.key} - {project.name} ({len(task_count)} tasks removed)",
        old_value=project.status.value,
    )
    # activity rows for the deleted project must survive -> detach project reference
    from app.models.activity_log import ActivityLog

    db.query(ActivityLog).filter(ActivityLog.project_id == project.id).update({"project_id": None})
    db.delete(project)
    db.flush()
    broadcast_project_event(db, project.id, "project:deleted", {"project_id": str(project.id)})


# --------------------------------------------------------------------------
# Milestones
# --------------------------------------------------------------------------
def list_milestones(db: Session, project: Project) -> list[ProjectMilestone]:
    return list(
        db.execute(
            select(ProjectMilestone)
            .where(ProjectMilestone.project_id == project.id)
            .order_by(ProjectMilestone.due_date)
        ).scalars().all()
    )


def create_milestone(db: Session, *, actor: User, project: Project, payload) -> ProjectMilestone:
    Permissions(db, actor).assert_can_manage_project(project)
    existing = db.execute(
        select(ProjectMilestone).where(
            ProjectMilestone.project_id == project.id, ProjectMilestone.name == payload.name
        )
    ).scalars().first()
    if existing:
        raise ConflictError("A milestone with this name already exists in the project")
    milestone = ProjectMilestone(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        due_date=payload.due_date,
    )
    db.add(milestone)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="MILESTONE_CREATED",
        entity_type="milestone",
        entity_id=milestone.id,
        project_id=project.id,
        summary=f"{actor.full_name} added milestone {milestone.name}",
    )
    broadcast_project_event(db, project.id, "milestone:created", {"project_id": str(project.id)})
    return milestone


def update_milestone(db: Session, *, actor: User, project: Project, milestone: ProjectMilestone, payload) -> ProjectMilestone:
    Permissions(db, actor).assert_can_manage_project(project)
    data = payload.model_dump(exclude_unset=True)
    old_status = milestone.status
    for field, value in data.items():
        if field == "status":
            setattr(milestone, "status", MilestoneStatus(value))
            if MilestoneStatus(value) == MilestoneStatus.COMPLETED:
                milestone.completed_at = datetime.utcnow()
        else:
            setattr(milestone, field, value)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="MILESTONE_UPDATED",
        entity_type="milestone",
        entity_id=milestone.id,
        project_id=project.id,
        summary=f"{actor.full_name} updated milestone {milestone.name}",
        old_value=old_status.value if hasattr(old_status, "value") else str(old_status),
        new_value=milestone.status.value,
    )
    broadcast_project_event(db, project.id, "milestone:updated", {"project_id": str(project.id)})
    return milestone


def delete_milestone(db: Session, *, actor: User, project: Project, milestone: ProjectMilestone) -> None:
    Permissions(db, actor).assert_can_manage_project(project)
    db.delete(milestone)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="MILESTONE_DELETED",
        entity_type="milestone",
        entity_id=milestone.id,
        project_id=project.id,
        summary=f"{actor.full_name} removed milestone {milestone.name}",
    )
