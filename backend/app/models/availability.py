from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, Enum as SAEnum, Float, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import TimeOffStatus


class UserTimeOff(UUIDMixin, TimestampMixin, Base):
    """Planned unavailability (leave, on-call, partial allocation).

    The workload engine subtracts these windows from a person's capacity so recommendations
    account for *availability*, not just assignment counts.
    """

    __tablename__ = "user_time_off"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="time_off_date_order"),
        CheckConstraint("hours_per_day >= 0 AND hours_per_day <= 24", name="time_off_hours_range"),
        Index("ix_user_time_off_user_dates", "user_id", "start_date", "end_date"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    #: hours unavailable per working day inside the window (0 = fully unavailable)
    hours_per_day: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reason: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[TimeOffStatus] = mapped_column(
        SAEnum(TimeOffStatus, name="time_off_status", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=TimeOffStatus.APPROVED,
    )
