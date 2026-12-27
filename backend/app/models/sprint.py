from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, DateTime, Enum as SAEnum, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import SprintStatus

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project


class Sprint(UUIDMixin, TimestampMixin, Base):
    """A time-boxed slice of a project with a goal and (optionally) a capacity budget.

    Only one sprint per project may be ACTIVE at a time - enforced in the service layer
    inside the same transaction that flips the status.
    """

    __tablename__ = "sprints"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_sprints_project_name"),
        CheckConstraint("end_date >= start_date", name="sprint_date_order"),
        CheckConstraint("capacity_hours IS NULL OR capacity_hours >= 0", name="sprint_capacity_positive"),
        Index("ix_sprints_project_status", "project_id", "status"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[SprintStatus] = mapped_column(
        SAEnum(SprintStatus, name="sprint_status", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=SprintStatus.PLANNED,
        index=True,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    capacity_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: snapshot of committed points taken when the sprint was activated (immutable baseline)
    committed_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    completed_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    carried_over_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    project: Mapped["Project"] = relationship()
