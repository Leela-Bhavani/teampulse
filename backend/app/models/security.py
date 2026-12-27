"""Refresh-token rotation chains and structured security audit events."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import SecurityEventType, SecuritySeverity


class RefreshToken(UUIDMixin, TimestampMixin, Base):
    """Opaque refresh token, stored as a SHA-256 hash.

    Rotation semantics (RFC 6749 / OAuth 2.0 BCP):
      * every refresh issues a new token and revokes the previous one (`replaced_by_id`)
      * all tokens of one login share a `family_id`
      * presenting an already-revoked token is treated as theft: the whole family is revoked
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_user_active", "user_id", "revoked_at"),
        Index("ix_refresh_tokens_family", "family_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    family_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True
    )
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(400), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SecurityEvent(UUIDMixin, TimestampMixin, Base):
    """Append-only audit trail for authentication, authorization and administrative actions.

    Deliberately separate from `activity_logs` (product-facing feed): security events carry
    request context (ip, user agent, request id) and a severity, and are readable by admins only.
    """

    __tablename__ = "security_events"
    __table_args__ = (
        Index("ix_security_events_org_created", "organization_id", "created_at"),
        Index("ix_security_events_type", "event_type", "created_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[SecurityEventType] = mapped_column(
        SAEnum(SecurityEventType, name="security_event_type", native_enum=False, validate_strings=True, length=48),
        nullable=False,
        index=True,
    )
    severity: Mapped[SecuritySeverity] = mapped_column(
        SAEnum(SecuritySeverity, name="security_severity", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=SecuritySeverity.INFO,
    )
    summary: Mapped[str] = mapped_column(String(400), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(400), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
