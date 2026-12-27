"""GitHub integration persistence: encrypted PATs, project repositories, task links."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import GitHubLinkSource, GitHubLinkType

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project
    from app.models.user import User


class GitHubConnection(UUIDMixin, TimestampMixin, Base):
    """One GitHub account per TeamPulse user.

    The personal access token is stored **encrypted** (Fernet key derived from SECRET_KEY via
    HKDF) and is never serialised back to a client - responses only expose metadata.
    """

    __tablename__ = "github_connections"
    __table_args__ = (UniqueConstraint("user_id", name="uq_github_connections_user"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    github_login: Mapped[str] = mapped_column(String(120), nullable=False)
    github_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    token_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    token_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    scopes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    api_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="mock")
    rate_limit_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship()


class GitHubRepository(UUIDMixin, TimestampMixin, Base):
    """A repository tracked against exactly one project."""

    __tablename__ = "github_repositories"
    __table_args__ = (
        UniqueConstraint("project_id", "full_name", name="uq_github_repositories_project_repo"),
        Index("ix_github_repositories_org", "organization_id", "full_name"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    added_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    full_name: Mapped[str] = mapped_column(String(280), nullable=False, index=True)
    default_branch: Mapped[str] = mapped_column(String(120), nullable=False, default="main")
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: last synced commits/pull requests, so dashboards never depend on a live GitHub call
    activity_cache: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    activity_cached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship()


class GitHubLink(UUIDMixin, TimestampMixin, Base):
    """Snapshot of a commit or pull request linked to a task.

    Snapshots are stored locally so dashboards keep rendering during GitHub outages and so the
    rate-limit budget is spent on writes/refreshes instead of every page load.
    """

    __tablename__ = "github_links"
    __table_args__ = (
        UniqueConstraint("task_id", "link_type", "external_id", name="uq_github_links_task_external"),
        Index("ix_github_links_repository", "repository_id", "link_type"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("github_repositories.id", ondelete="CASCADE"), nullable=True, index=True
    )
    link_type: Mapped[GitHubLinkType] = mapped_column(
        SAEnum(GitHubLinkType, name="github_link_type", native_enum=False, validate_strings=True, length=16),
        nullable=False,
    )
    source: Mapped[GitHubLinkSource] = mapped_column(
        SAEnum(GitHubLinkSource, name="github_link_source", native_enum=False, validate_strings=True, length=16),
        nullable=False,
        default=GitHubLinkSource.MANUAL,
    )
    external_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    author_login: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(32), nullable=True)  # open|closed|merged
    review_state: Mapped[str | None] = mapped_column(String(32), nullable=True)  # approved|changes_requested|pending
    checks_state: Mapped[str | None] = mapped_column(String(32), nullable=True)  # success|failure|pending
    mergeable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    additions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deletions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    linked_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    raw: Mapped[str | None] = mapped_column(Text, nullable=True)
