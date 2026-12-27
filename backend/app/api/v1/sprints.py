"""Sprint endpoints: lifecycle, backlog, burndown and velocity."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import SprintStatus
from app.schemas.common import Message
from app.schemas.sprint import (
    BacklogOut,
    Burndown,
    SprintAssign,
    SprintAssignResult,
    SprintCompleteRequest,
    SprintCompletionResult,
    SprintCreate,
    SprintOut,
    SprintTaskResult,
    SprintUpdate,
    VelocityOut,
)
from app.services import sprint_service

router = APIRouter(prefix="/sprints", tags=["Sprints"])


@router.get("", response_model=list[SprintOut])
def list_sprints(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID = Query(..., description="Project whose sprints should be listed"),
    status_filter: list[SprintStatus] | None = Query(None, alias="status"),
):
    return sprint_service.list_sprints(
        db,
        actor=user,
        project_id=project_id,
        status_filter=[s.value for s in status_filter] if status_filter else None,
    )


@router.post("", response_model=SprintOut, status_code=status.HTTP_201_CREATED)
def create_sprint(payload: SprintCreate, db: DbSession, user: CurrentUser, project_id: uuid.UUID = Query(...)):
    sprint = sprint_service.create_sprint(db, actor=user, project_id=project_id, payload=payload)
    db.commit()
    return sprint_service.serialize_sprint(db, sprint)


@router.get("/backlog/{project_id}", response_model=BacklogOut)
def backlog(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    """Tasks that are not assigned to any sprint."""
    return sprint_service.backlog(db, actor=user, project_id=project_id)


@router.get("/velocity/{project_id}", response_model=VelocityOut)
def velocity(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    """Committed vs completed points for every finished sprint."""
    return sprint_service.velocity(db, actor=user, project_id=project_id)


@router.get("/{sprint_id}", response_model=SprintOut)
def get_sprint(sprint_id: uuid.UUID, db: DbSession, user: CurrentUser):
    sprint = sprint_service.get_sprint(db, actor=user, sprint_id=sprint_id)
    return sprint_service.serialize_sprint(db, sprint, with_tasks=True)


@router.patch("/{sprint_id}", response_model=SprintOut)
def update_sprint(sprint_id: uuid.UUID, payload: SprintUpdate, db: DbSession, user: CurrentUser):
    sprint = sprint_service.update_sprint(db, actor=user, sprint_id=sprint_id, payload=payload)
    db.commit()
    return sprint_service.serialize_sprint(db, sprint)


@router.delete("/{sprint_id}", response_model=Message)
def delete_sprint(sprint_id: uuid.UUID, db: DbSession, user: CurrentUser):
    sprint_service.delete_sprint(db, actor=user, sprint_id=sprint_id)
    db.commit()
    return Message(detail="Sprint deleted; its tasks returned to the backlog")


@router.post("/{sprint_id}/activate", response_model=SprintOut)
def activate_sprint(sprint_id: uuid.UUID, db: DbSession, user: CurrentUser):
    sprint = sprint_service.activate_sprint(db, actor=user, sprint_id=sprint_id)
    db.commit()
    return sprint_service.serialize_sprint(db, sprint)


@router.post("/{sprint_id}/complete", response_model=SprintCompletionResult)
def complete_sprint(
    sprint_id: uuid.UUID, db: DbSession, user: CurrentUser, payload: SprintCompleteRequest | None = None
):
    result = sprint_service.complete_sprint(
        db,
        actor=user,
        sprint_id=sprint_id,
        move_incomplete_to=payload.move_incomplete_to if payload else None,
    )
    db.commit()
    return result


@router.post("/{sprint_id}/tasks", response_model=SprintAssignResult)
def assign_tasks(sprint_id: uuid.UUID, payload: SprintAssign, db: DbSession, user: CurrentUser):
    result = sprint_service.assign_tasks(db, actor=user, sprint_id=sprint_id, task_ids=payload.task_ids)
    db.commit()
    return result


@router.delete("/{sprint_id}/tasks/{task_id}", response_model=SprintTaskResult)
def remove_task(sprint_id: uuid.UUID, task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    result = sprint_service.remove_task(db, actor=user, sprint_id=sprint_id, task_id=task_id)
    db.commit()
    return result


@router.get("/{sprint_id}/burndown", response_model=Burndown)
def burndown(sprint_id: uuid.UUID, db: DbSession, user: CurrentUser):
    sprint = sprint_service.get_sprint(db, actor=user, sprint_id=sprint_id)
    return sprint_service.burndown(db, sprint)
