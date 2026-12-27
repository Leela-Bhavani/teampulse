from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Message
from app.schemas.task import DependencyCreate, DependencyOut
from app.services import dependency_service, task_service

router = APIRouter(prefix="/dependencies", tags=["Dependencies"])


@router.post("", response_model=DependencyOut, status_code=status.HTTP_201_CREATED)
def create_dependency(payload: DependencyCreate, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, payload.task_id, user)
    dependency = task_service.add_dependency(
        db, actor=user, task=task, prerequisite_id=payload.depends_on_task_id
    )
    db.commit()
    graph = task_service.dependencies_for(db, task_service.get_task(db, payload.task_id, user))
    match = next(d for d in graph["prerequisites"] if d["id"] == dependency.id)
    return match


@router.delete("/{dependency_id}", response_model=Message)
def delete_dependency(dependency_id: uuid.UUID, db: DbSession, user: CurrentUser, task_id: uuid.UUID):
    from app.core.exceptions import NotFoundError
    from app.models.task import TaskDependency

    dependency = db.get(TaskDependency, dependency_id)
    if not dependency or dependency.task_id != task_id:
        raise NotFoundError("Dependency not found")
    task = task_service.get_task(db, task_id, user)
    task_service.remove_dependency(db, actor=user, task=task, dependency_id=dependency_id)
    db.commit()
    return Message(detail="Dependency removed")


@router.get("/project/{project_id}/risks", response_model=list[dict])
def delayed_dependency_risks(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    from app.services import project_service

    project_service.get_project(db, project_id, user)
    return dependency_service.delayed_dependencies(db, project_id)
