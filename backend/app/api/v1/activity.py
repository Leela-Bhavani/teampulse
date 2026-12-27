from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, DbSession, PaginationDep, require_roles
from app.repositories.activity_repo import ActivityRepository
from app.schemas.activity import ActivityOut
from app.services import serializers
from app.models.enums import SecurityEventType, SecuritySeverity, UserRole
from app.services.access import Permissions
from app.services.security_audit import list_security_events

router = APIRouter(prefix="/activity", tags=["Activity"])


@router.get("", response_model=list[ActivityOut])
def activity_feed(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
):
    perms = Permissions(db, user)
    if project_id:
        from app.services import project_service

        project_service.get_project(db, project_id, user)
        project_ids: list[uuid.UUID] | None = [project_id]
    else:
        project_ids = perms.visible_project_ids()
    rows = db.execute(
        ActivityRepository(db).feed(
            organization_id=user.organization_id, project_ids=project_ids, limit=limit
        )
    ).scalars().all()
    return [serializers.activity_out(row) for row in rows]


@router.get("/security", dependencies=[Depends(require_roles(UserRole.ADMIN))])
def security_audit(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    event_type: SecurityEventType | None = None,
    severity: SecuritySeverity | None = None,
    actor_id: uuid.UUID | None = None,
):
    """Administrator-only audit trail of authentication and privileged actions."""
    rows, total = list_security_events(
        db,
        organization_id=user.organization_id,
        event_type=event_type,
        severity=severity,
        actor_id=actor_id,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return {
        "items": [
            {
                "id": row.id,
                "event_type": row.event_type,
                "severity": row.severity,
                "summary": row.summary,
                "actor_id": row.actor_id,
                "actor_email": row.actor_email,
                "target_user_id": row.target_user_id,
                "ip_address": row.ip_address,
                "user_agent": row.user_agent,
                "request_id": row.request_id,
                "metadata": row.metadata_json,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "total": total,
        "page": pagination.page,
        "page_size": pagination.page_size,
    }
