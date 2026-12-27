from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.analytics import DashboardStats, WorkloadResponse
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(
    db: DbSession,
    user: CurrentUser,
    scope: str | None = Query(None, pattern="^(auto|admin|manager|leader|developer)$"),
    project_id: uuid.UUID | None = None,
    days: int = Query(30, ge=7, le=120),
):
    return analytics_service.dashboard(db, actor=user, scope=scope, project_id=project_id, days=days)


@router.get("/workload", response_model=WorkloadResponse)
def workload(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
):
    return analytics_service.workload(db, actor=user, project_id=project_id, team_id=team_id)


@router.get("/projects/health", response_model=list[dict])
def project_health(db: DbSession, user: CurrentUser):
    return analytics_service.project_health_list(db, actor=user)
