"""Server-side activity log (audit trail) writer."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog
from app.models.user import User


def log_activity(
    db: Session,
    *,
    actor: User | None,
    action: str,
    entity_type: str,
    summary: str,
    organization_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    entity_id: uuid.UUID | None = None,
    old_value: Any = None,
    new_value: Any = None,
) -> ActivityLog:
    entry = ActivityLog(
        organization_id=organization_id or (actor.organization_id if actor else None),
        project_id=project_id,
        actor_id=actor.id if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        old_value=None if old_value is None else str(old_value),
        new_value=None if new_value is None else str(new_value),
    )
    db.add(entry)
    db.flush()
    return entry
