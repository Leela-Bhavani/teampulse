"""Refresh-token issuance, rotation, reuse detection and revocation.

Why an opaque token instead of a refresh JWT?
  * it can be revoked immediately (a JWT cannot without server state anyway)
  * the database stores only a SHA-256 hash, so a database leak does not hand over sessions
  * rotation + reuse detection gives us a real defence against stolen refresh tokens
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import hash_token
from app.core.exceptions import AuthenticationError
from app.core.logging import get_logger
from app.models.enums import SecurityEventType
from app.models.security import RefreshToken
from app.models.user import User
from app.services.security_audit import log_security_event

logger = get_logger("tokens")

MAX_USER_AGENT = 400


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """psycopg may hand back naive datetimes depending on the column/nullability path."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def issue_refresh_token(
    db: Session,
    *,
    user: User,
    ip: str | None = None,
    user_agent: str | None = None,
    family_id: uuid.UUID | None = None,
    family_created_at: datetime | None = None,
    parent: RefreshToken | None = None,
) -> tuple[RefreshToken, str]:
    raw = secrets.token_urlsafe(48)
    now = _now()
    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or uuid.uuid4(),
        family_created_at=family_created_at or now,
        parent_id=parent.id if parent else None,
        issued_at=now,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        user_agent=(user_agent or "")[:MAX_USER_AGENT] or None,
        ip_address=ip,
        last_used_at=now,
    )
    db.add(record)
    db.flush()
    return record, raw


def _revoke(db: Session, record: RefreshToken, reason: str, now: datetime) -> None:
    if record.revoked_at is None:
        record.revoked_at = now
        record.revoked_reason = reason


def revoke_family(db: Session, family_id: uuid.UUID, reason: str) -> int:
    now = _now()
    rows = db.execute(select(RefreshToken).where(RefreshToken.family_id == family_id)).scalars().all()
    count = 0
    for row in rows:
        if row.revoked_at is None:
            _revoke(db, row, reason, now)
            count += 1
    return count


def rotate(
    db: Session,
    *,
    raw_token: str,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[User, RefreshToken, str]:
    """Exchange a refresh token for a new one. Raises AuthenticationError on any anomaly."""
    record = (
        db.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        .scalars()
        .first()
    )
    if record is None:
        raise AuthenticationError("Invalid refresh token")

    now = _now()
    # --- reuse detection: a rotated (or revoked) token must never be presented again ---------
    if record.revoked_at is not None:
        revoke_family(db, record.family_id, reason="reuse_detected")
        affected_user = db.get(User, record.user_id)
        log_security_event(
            db,
            SecurityEventType.REFRESH_REUSE_DETECTED,
            f"Revoked refresh token replayed; all sessions in the family were revoked ({record.user_id})",
            actor_email=affected_user.email if affected_user else None,
            organization_id=affected_user.organization_id if affected_user else None,
            target_user_id=record.user_id,
            ip_address=ip,
            user_agent=user_agent,
            metadata={"family_id": str(record.family_id), "token_id": str(record.id)},
        )
        raise AuthenticationError("Refresh token has already been used. All sessions were revoked.")

    if _as_utc(record.expires_at) <= now:
        _revoke(db, record, "expired", now)
        raise AuthenticationError("Refresh token expired, please sign in again")

    if now - _as_utc(record.family_created_at) > timedelta(days=settings.REFRESH_TOKEN_FAMILY_MAX_DAYS):
        revoke_family(db, record.family_id, reason="family_expired")
        raise AuthenticationError("Session is too old, please sign in again")

    user = db.get(User, record.user_id)
    if not user or not user.is_active:
        revoke_family(db, record.family_id, reason="user_inactive")
        raise AuthenticationError("This account is no longer active")

    # --- rotate -------------------------------------------------------------------------------
    _revoke(db, record, "rotated", now)
    new_record, raw = issue_refresh_token(
        db,
        user=user,
        ip=ip,
        user_agent=user_agent,
        family_id=record.family_id,
        family_created_at=_as_utc(record.family_created_at),
        parent=record,
    )
    record.replaced_by_id = new_record.id
    db.flush()
    return user, new_record, raw


def revoke_by_raw_token(db: Session, raw_token: str, reason: str = "logout") -> bool:
    record = (
        db.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        .scalars()
        .first()
    )
    if record is None:
        return False
    revoke_family(db, record.family_id, reason)
    return True


def revoke_all_for_user(db: Session, user_id: uuid.UUID, reason: str = "logout_all") -> int:
    now = _now()
    rows = (
        db.execute(
            select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        )
        .scalars()
        .all()
    )
    for row in rows:
        _revoke(db, row, reason, now)
    return len(rows)


def revoke_session(db: Session, *, user_id: uuid.UUID, session_id: uuid.UUID, reason: str = "revoked_by_user") -> bool:
    record = db.get(RefreshToken, session_id)
    if not record or record.user_id != user_id:
        return False
    revoke_family(db, record.family_id, reason)
    return True


def active_sessions(db: Session, user_id: uuid.UUID) -> list[RefreshToken]:
    now = _now()
    rows = (
        db.execute(
            select(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .order_by(RefreshToken.issued_at.desc())
        )
        .scalars()
        .all()
    )
    return [r for r in rows if _as_utc(r.expires_at) > now]


def is_session_active(db: Session, raw_token: str) -> bool:  # pragma: no cover - helper for WS
    record = (
        db.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        .scalars()
        .first()
    )
    return bool(record and record.revoked_at is None and _as_utc(record.expires_at) > _now())


def prune_expired(db: Session, older_than_days: int = 7) -> int:
    """Housekeeping: delete token rows that expired (or were revoked) a while ago."""
    cutoff = _now() - timedelta(days=older_than_days)
    rows = (
        db.execute(select(RefreshToken).where(RefreshToken.expires_at < cutoff)).scalars().all()
    )
    for row in rows:
        db.delete(row)
    return len(rows)
