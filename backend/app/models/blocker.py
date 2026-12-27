from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import BlockerStatus, Priority

if TYPE_CHECKING:  # pragma: no cover
    from app.models.user import User


class Blocker(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "blockers"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[Priority] = mapped_column(
        SAEnum(Priority, name="blocker_severity", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=Priority.MEDIUM,
        index=True,
    )
    status: Mapped[BlockerStatus] = mapped_column(
        SAEnum(BlockerStatus, name="blocker_status", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=BlockerStatus.OPEN,
        index=True,
    )
    reported_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reported_by: Mapped["User"] = relationship(foreign_keys=[reported_by_id])
    resolved_by: Mapped["User | None"] = relationship(foreign_keys=[resolved_by_id])
    comments: Mapped[list["BlockerComment"]] = relationship(
        back_populates="blocker", cascade="all, delete-orphan"
    )


class BlockerComment(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "blocker_comments"

    blocker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blockers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)

    blocker: Mapped["Blocker"] = relationship(back_populates="comments")
    author: Mapped["User"] = relationship()
