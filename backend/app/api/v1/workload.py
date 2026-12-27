"""Smart workload distribution endpoints (advisory) + availability management."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, RequestInfoDep
from app.schemas.common import Message
from app.schemas.workload import (
    ApplyReassignment,
    CapacityOverview,
    ReassignmentResult,
    RecommendationResponse,
    TimeOffCreate,
    TimeOffOut,
)
from app.services import workload_service

router = APIRouter(prefix="/workload", tags=["Workload"])


@router.get("/capacity", response_model=CapacityOverview)
def capacity(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
):
    """Capacity vs weighted load for everyone in scope (estimates, priorities, availability)."""
    return workload_service.capacity_overview(db, actor=user, project_id=project_id, team_id=team_id)


@router.get("/recommendations", response_model=RecommendationResponse)
def recommendations(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    limit: int = Query(10, ge=1, le=50),
):
    """Explainable rebalancing suggestions. Read-only: nothing is reassigned here."""
    return workload_service.recommendations(
        db, actor=user, project_id=project_id, team_id=team_id, limit=limit
    )


@router.post("/apply", response_model=ReassignmentResult, status_code=status.HTTP_200_OK)
def apply_recommendation(
    payload: ApplyReassignment, db: DbSession, user: CurrentUser, info: RequestInfoDep
):
    """Approve one suggested move. Requires planner rights and names the destination explicitly."""
    previous_name = None
    from app.models.task import Task

    task_before = db.get(Task, payload.task_id)
    if task_before and task_before.assignee:
        previous_name = task_before.assignee.full_name
    task = workload_service.apply_recommendation(
        db,
        actor=user,
        task_id=payload.task_id,
        to_user_id=payload.to_user_id,
        note=payload.note,
        info=info,
    )
    db.commit()
    db.refresh(task)
    return ReassignmentResult(
        task_id=task.id,
        title=task.title,
        assignee_id=task.assignee_id,
        assignee_name=task.assignee.full_name if task.assignee else None,
        previous_assignee_name=previous_name,
        message="Task reassigned after explicit approval",
    )


@router.get("/availability", response_model=list[TimeOffOut])
def availability(db: DbSession, user: CurrentUser, user_id: uuid.UUID | None = None):
    return workload_service.list_time_off(db, actor=user, user_id=user_id)


@router.post("/availability", response_model=TimeOffOut, status_code=status.HTTP_201_CREATED)
def create_availability(payload: TimeOffCreate, db: DbSession, user: CurrentUser):
    window = workload_service.create_time_off(db, actor=user, payload=payload)
    db.commit()
    return window


@router.delete("/availability/{time_off_id}", response_model=Message)
def delete_availability(time_off_id: uuid.UUID, db: DbSession, user: CurrentUser):
    workload_service.delete_time_off(db, actor=user, time_off_id=time_off_id)
    db.commit()
    return Message(detail="Availability window removed")
