from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import GitHubLinkType


class GitHubConnectRequest(BaseModel):
    #: personal access token; stored encrypted and never returned by any endpoint
    token: str = Field(min_length=8, max_length=255)
    login_hint: str | None = Field(None, max_length=120)


class GitHubConnectionStatus(BaseModel):
    connected: bool
    api_mode: str = "mock"
    github_login: str | None = None
    scopes: str | None = None
    connected_at: datetime | None = None
    last_used_at: datetime | None = None
    rate_limit_remaining: int | None = None
    rate_limit_limit: int | None = None
    rate_limit_reset_at: datetime | None = None
    tracked_repositories: int = 0


class GitHubRepositoryOut(BaseModel):
    id: uuid.UUID
    owner: str
    name: str
    full_name: str
    default_branch: str
    is_private: bool
    project_id: uuid.UUID | None = None
    project_key: str | None = None
    last_synced_at: datetime | None = None
    activity_cached_at: datetime | None = None
    commit_count: int = 0
    pull_request_count: int = 0


class GitHubAvailableRepository(BaseModel):
    full_name: str
    owner: str
    name: str
    default_branch: str
    private: bool
    description: str | None = None
    already_tracked: bool = False


class GitHubLinkOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    link_type: GitHubLinkType
    external_id: str
    number: int | None = None
    title: str
    url: str
    author_login: str | None = None
    state: str | None = None
    review_state: str | None = None
    checks_state: str | None = None
    mergeable: bool | None = None
    merged_at: datetime | None = None
    additions: int | None = None
    deletions: int | None = None
    committed_at: datetime | None = None
    source: str
    created_at: datetime


class GitHubSuggestion(BaseModel):
    link_type: GitHubLinkType
    external_id: str
    #: identifiers needed to accept the suggestion without another lookup
    repository_id: uuid.UUID | None = None
    repository: str | None = None
    number: int | None = None
    title: str
    url: str
    author_login: str | None = None
    reason: str


class TaskGitHubDetail(BaseModel):
    task_id: uuid.UUID
    task_reference: str
    links: list[GitHubLinkOut]
    suggestions: list[GitHubSuggestion]
    pull_request_summary: dict[str, int]
    last_synced_at: datetime | None = None


class GitHubLinkCreate(BaseModel):
    task_id: uuid.UUID
    repository_id: uuid.UUID
    link_type: GitHubLinkType = GitHubLinkType.PULL_REQUEST
    #: PR number for pull requests, commit SHA for commits
    identifier: str = Field(min_length=1, max_length=120)


class ProjectActivity(BaseModel):
    project_id: uuid.UUID
    repositories: list[GitHubRepositoryOut]
    recent_commits: list[dict[str, Any]]
    recent_pull_requests: list[dict[str, Any]]
    summary: dict[str, Any]
    last_synced_at: datetime | None = None
    stale: bool = False


class SyncResult(BaseModel):
    repositories_synced: int
    commits_seen: int
    pull_requests_seen: int
    links_created: int
    notifications_sent: int
    rate_limit_remaining: int | None = None
    errors: list[str] = []
