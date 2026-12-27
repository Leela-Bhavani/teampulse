from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, PaginationDep, require_roles
from app.core.exceptions import NotFoundError
from app.models.enums import Priority, ProjectStatus, UserRole
from app.repositories.milestone_repo import MilestoneRepository
from app.repositories.project_repo import ProjectRepository
from app.schemas.common import Message, Page
from app.schemas.project import (
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    ProjectCreate,
    ProjectDetail,
    ProjectSummary,
    ProjectUpdate,
)
from app.services import project_service
from app.services.access import Permissions
from app.services.health_service import evaluate_project

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=Page[ProjectSummary])
def list_projects(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    q: str | None = Query(None, description="Search name, key or description"),
    status_filter: list[ProjectStatus] | None = Query(None, alias="status"),
    priority: list[Priority] | None = Query(None),
    manager_id: uuid.UUID | None = None,
    sort_by: str = Query("created_at", pattern="^(created_at|deadline|name|priority|status|start_date)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
):
    items, total = project_service.list_projects(
        db,
        actor=user,
        q=q,
        status=[s.value for s in status_filter] if status_filter else None,
        priority=[p.value for p in priority] if priority else None,
        manager_id=manager_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return Page[ProjectSummary](items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: DbSession,
    user: Annotated[object, Depends(require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))],
):
    project = project_service.create_project(db, actor=user, payload=payload)
    db.commit()
    project = ProjectRepository(db).get_with_manager(project.id)
    from app.services.serializers import project_detail

    return project_detail(db, project)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    from app.services.serializers import project_detail

    return project_detail(db, project)


@router.patch("/{project_id}", response_model=ProjectDetail)
def update_project(project_id: uuid.UUID, payload: ProjectUpdate, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    project_service.update_project(db, actor=user, project=project, payload=payload)
    db.commit()
    from app.services.serializers import project_detail

    return project_detail(db, project_service.get_project(db, project_id, user))


@router.delete("/{project_id}", response_model=Message)
def delete_project(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    project_service.delete_project(db, actor=user, project=project)
    db.commit()
    return Message(detail="Project deleted")


@router.get("/{project_id}/health", response_model=dict)
def project_health(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    return evaluate_project(db, project)


@router.get("/{project_id}/milestones", response_model=list[MilestoneOut])
def list_milestones(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    return [MilestoneOut.model_validate(m) for m in project_service.list_milestones(db, project)]


@router.post("/{project_id}/milestones", response_model=MilestoneOut, status_code=status.HTTP_201_CREATED)
def create_milestone(project_id: uuid.UUID, payload: MilestoneCreate, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    milestone = project_service.create_milestone(db, actor=user, project=project, payload=payload)
    db.commit()
    return MilestoneOut.model_validate(milestone)


@router.patch("/{project_id}/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    project_id: uuid.UUID, milestone_id: uuid.UUID, payload: MilestoneUpdate, db: DbSession, user: CurrentUser
):
    project = project_service.get_project(db, project_id, user)
    milestone = MilestoneRepository(db).get(milestone_id)
    if not milestone or milestone.project_id != project_id:
        raise NotFoundError("Milestone not found")
    updated = project_service.update_milestone(db, actor=user, project=project, milestone=milestone, payload=payload)
    db.commit()
    return MilestoneOut.model_validate(updated)


@router.delete("/{project_id}/milestones/{milestone_id}", response_model=Message)
def delete_milestone(project_id: uuid.UUID, milestone_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    milestone = MilestoneRepository(db).get(milestone_id)
    if not milestone or milestone.project_id != project_id:
        raise NotFoundError("Milestone not found")
    project_service.delete_milestone(db, actor=user, project=project, milestone=milestone)
    db.commit()
    return Message(detail="Milestone deleted")


@router.get("/{project_id}/members", response_model=list[dict])
def project_members(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    project = project_service.get_project(db, project_id, user)
    perms = Permissions(db, user)
    perms.assert_can_view_project(project)
    from app.repositories.user_repo import UserRepository
    from app.services.serializers import user_brief

    rows = ProjectRepository(db).members(project_id)
    users = UserRepository(db).by_ids([row.user_id for row in rows])
    return [user_brief(u) for u in users]
