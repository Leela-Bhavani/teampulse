"""Structured security audit logging (append-only, admin-readable)."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger, request_id_ctx
from app.models.enums import SecurityEventType, SecuritySeverity
from app.models.security import SecurityEvent
from app.models.user import User

logger = get_logger("security")

#: events that warrant a louder signal in monitoring
CRITICAL_EVENTS = {
    SecurityEventType.REFRESH_REUSE_DETECTED,
    SecurityEventType.GITHUB_WEBHOOK_REJECTED,
    SecurityEventType.PERMISSION_DENIED,
}


def log_security_event(
    db: Session,
    event_type: SecurityEventType,
    summary: str,
    *,
    actor: User | None = None,
    actor_email: str | None = None,
    organization_id: uuid.UUID | None = None,
    target_user_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    severity: SecuritySeverity | None = None,
    metadata: dict[str, Any] | None = None,
) -> SecurityEvent:
    if severity is None:
        severity = SecuritySeverity.CRITICAL if event_type in CRITICAL_EVENTS else SecuritySeverity.INFO
    target_user = db.get(User, target_user_id) if target_user_id else None
    if organization_id is None and actor is None and target_user is not None:
        # anonymous/automated events still belong to the tenant of the affected user
        organization_id = target_user.organization_id
    if actor_email is None and actor is None and target_user is not None:
        actor_email = target_user.email
    event = SecurityEvent(
        organization_id=organization_id or (actor.organization_id if actor else None),
        actor_id=actor.id if actor else None,
        actor_email=(actor.email if actor else actor_email),
        target_user_id=target_user_id,
        event_type=event_type,
        severity=severity,
        summary=summary[:400],
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id_ctx.get(),
        metadata_json=metadata,
    )
    db.add(event)
    log_extra = {
        "event_type": event_type.value,
        "severity": severity.value,
        "ip": ip_address,
        "actor_email": event.actor_email,
    }
    if severity == SecuritySeverity.CRITICAL:
        logger.warning("security event: %s", summary, extra=log_extra)
    else:
        logger.info("security event: %s", summary, extra=log_extra)
    return event


def list_security_events(
    db: Session,
    *,
    organization_id: uuid.UUID,
    event_type: SecurityEventType | None = None,
    severity: SecuritySeverity | None = None,
    actor_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[SecurityEvent], int]:
    stmt = select(SecurityEvent).where(SecurityEvent.organization_id == organization_id)
    if event_type:
        stmt = stmt.where(SecurityEvent.event_type == event_type)
    if severity:
        stmt = stmt.where(SecurityEvent.severity == severity)
    if actor_id:
        stmt = stmt.where(SecurityEvent.actor_id == actor_id)
    total = len(db.execute(stmt).scalars().all())
    rows = (
        db.execute(
            stmt.order_by(SecurityEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(rows), total
