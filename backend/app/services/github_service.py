"""GitHub integration service.

Responsibilities
----------------
* Connect/disconnect a developer's GitHub account (PAT encrypted at rest).
* Associate repositories with projects.
* Link commits and pull requests to tasks - manually, on sync, or from verified webhooks.
* Keep a local snapshot of repository activity so dashboards never depend on a live API call.
* Translate GitHub rate-limit conditions into an explicit 429 for the caller.

Nothing here contacts the network unless ``GITHUB_API_MODE=live`` and an operator has authorised
the integration; the deterministic mock client is the default and powers the test suite.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret, fingerprint
from app.core.exceptions import (
    ConflictError,
    IntegrationAuthError,
    IntegrationError,
    IntegrationRateLimitError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.core.logging import get_logger
from app.models.enums import (
    GitHubLinkSource,
    GitHubLinkType,
    NotificationType,
    SecurityEventType,
    TaskStatus,
)
from app.models.github import GitHubConnection, GitHubLink, GitHubRepository
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.github import (
    TASK_REFERENCE_PATTERN,
    GitHubApiError,
    GitHubAuthError,
    GitHubClient,
    GitHubCommit,
    GitHubPullRequest,
    GitHubRateLimitExceeded,
    MockTaskReference,
    get_client,
)
from app.services.notification_service import create_notifications, project_stakeholder_ids
from app.services.security_audit import log_security_event

logger = get_logger("github")

STALE_AFTER = timedelta(hours=6)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def task_reference(task: Task) -> str:
    """Public task handle used in commit messages / PR titles: ``TP-<8 hex chars>``."""
    return f"TP-{str(task.id).replace('-', '')[:8]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def extract_references(text: str | None) -> list[str]:
    if not text:
        return []
    return [match.group(1).lower() for match in TASK_REFERENCE_PATTERN.finditer(text)]


def _connection(db: Session, user: User) -> GitHubConnection | None:
    return (
        db.execute(
            select(GitHubConnection).where(
                GitHubConnection.user_id == user.id, GitHubConnection.revoked_at.is_(None)
            )
        )
        .scalars()
        .first()
    )


def _mock_references(db: Session, project_id: uuid.UUID | None = None) -> list[MockTaskReference]:
    """Give the mock client real task ids so fixtures line up with the seeded project."""
    stmt = select(Task).order_by(Task.created_at).limit(8)
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    tasks = db.execute(stmt).scalars().all()
    references: list[MockTaskReference] = []
    for index, task in enumerate(tasks):
        references.append(
            MockTaskReference(
                ref=str(task.id).replace("-", "")[:8],
                subject=task.title[:60],
                pr_number=100 + index,
                pr_title=task.title[:80],
                pr_state="open" if task.status != TaskStatus.COMPLETED else "merged",
                merged=task.status == TaskStatus.COMPLETED,
                review_state="approved" if task.status in (TaskStatus.IN_REVIEW, TaskStatus.COMPLETED) else "pending",
                checks_state="success" if task.status != TaskStatus.BLOCKED else "failure",
            )
        )
    return references


def client_for(db: Session, user: User) -> tuple[GitHubClient, GitHubConnection]:
    connection = _connection(db, user)
    if not connection:
        raise ValidationError("Connect your GitHub account first")
    client = get_client(_mock_references(db))
    return client, connection


def _token(connection: GitHubConnection) -> str:
    return decrypt_secret(connection.token_ciphertext)


def _record_rate_limit(db: Session, connection: GitHubConnection, client: GitHubClient) -> None:
    try:
        limits = client.rate_limit(_token(connection))
    except (GitHubApiError, GitHubRateLimitExceeded):
        return
    connection.rate_limit_remaining = limits.remaining
    connection.rate_limit_limit = limits.limit
    connection.rate_limit_reset_at = limits.reset_at
    connection.last_used_at = _now()
    db.flush()


def _handle_client_error(db: Session, connection: GitHubConnection, exc: Exception, info=None) -> None:
    """Translate client exceptions into API-level errors and keep the connection status honest."""
    if isinstance(exc, GitHubRateLimitExceeded):
        connection.rate_limit_remaining = 0
        connection.rate_limit_reset_at = exc.reset_at
        log_security_event(
            db,
            SecurityEventType.GITHUB_RATE_LIMITED,
            f"GitHub rate limit reached while using {connection.github_login}'s token",
            actor_email=connection.github_login,
            organization_id=connection.organization_id,
            ip_address=getattr(info, "ip", None),
            user_agent=getattr(info, "user_agent", None),
            metadata={"reset_at": exc.reset_at.isoformat() if exc.reset_at else None},
        )
        raise IntegrationRateLimitError(
            "GitHub rate limit reached. Data shown is the last synced snapshot.", retry_after=exc.retry_after
        )
    if isinstance(exc, GitHubAuthError):
        raise IntegrationAuthError("GitHub rejected the stored token. Please reconnect your account.")
    if isinstance(exc, GitHubApiError):
        raise IntegrationError(str(exc))
    raise


# ---------------------------------------------------------------------------
# connection lifecycle
# ---------------------------------------------------------------------------
def connection_status(db: Session, actor: User) -> dict[str, Any]:
    connection = _connection(db, actor)
    tracked = 0
    if connection:
        tracked = len(
            db.execute(
                select(GitHubRepository.id).where(GitHubRepository.organization_id == actor.organization_id)
            ).scalars().all()
        )
    return {
        "connected": bool(connection),
        "api_mode": settings.GITHUB_API_MODE,
        "github_login": connection.github_login if connection else None,
        "scopes": connection.scopes if connection else None,
        "connected_at": connection.created_at if connection else None,
        "last_used_at": connection.last_used_at if connection else None,
        "rate_limit_remaining": connection.rate_limit_remaining if connection else None,
        "rate_limit_limit": connection.rate_limit_limit if connection else None,
        "rate_limit_reset_at": connection.rate_limit_reset_at if connection else None,
        "tracked_repositories": tracked,
    }


def connect(db: Session, *, actor: User, token: str, info=None) -> GitHubConnection:
    """Validate the PAT against GitHub, then store it encrypted (replacing any prior token)."""
    client = get_client(_mock_references(db))
    try:
        account = client.get_account(token)
    except (GitHubAuthError, GitHubApiError, GitHubRateLimitExceeded) as exc:
        _handle_client_error(db, GitHubConnection(user_id=actor.id, organization_id=actor.organization_id,
                                                  github_login="unknown", token_ciphertext="", token_fingerprint=""), exc, info)
        raise  # pragma: no cover - _handle_client_error always raises

    existing = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == actor.id)
    ).scalars().first()
    if existing:
        existing.token_ciphertext = encrypt_secret(token)
        existing.token_fingerprint = fingerprint(token)
        existing.github_login = account.login
        existing.github_user_id = account.id
        existing.scopes = account.scopes or settings.GITHUB_REQUESTED_SCOPES
        existing.api_mode = client.mode
        existing.revoked_at = None
        existing.last_used_at = _now()
        connection = existing
    else:
        connection = GitHubConnection(
            user_id=actor.id,
            organization_id=actor.organization_id,
            github_login=account.login,
            github_user_id=account.id,
            token_ciphertext=encrypt_secret(token),
            token_fingerprint=fingerprint(token),
            scopes=account.scopes or settings.GITHUB_REQUESTED_SCOPES,
            api_mode=client.mode,
            last_used_at=_now(),
        )
        db.add(connection)
    db.flush()
    _record_rate_limit(db, connection, client)
    log_activity(
        db,
        actor=actor,
        action="GITHUB_CONNECTED",
        entity_type="user",
        entity_id=actor.id,
        summary=f"{actor.full_name} connected GitHub account {account.login}",
    )
    log_security_event(
        db,
        SecurityEventType.GITHUB_CONNECTED,
        f"GitHub account {account.login} connected by {actor.email} (mode={client.mode})",
        actor=actor,
        ip_address=getattr(info, "ip", None),
        user_agent=getattr(info, "user_agent", None),
        metadata={"mode": client.mode, "scopes": connection.scopes},
    )
    return connection


def disconnect(db: Session, *, actor: User, info=None) -> None:
    connection = _connection(db, actor)
    if not connection:
        raise NotFoundError("No GitHub account is connected")
    connection.revoked_at = _now()
    connection.token_ciphertext = ""  # destroy the credential material immediately
    log_security_event(
        db,
        SecurityEventType.GITHUB_DISCONNECTED,
        f"GitHub account {connection.github_login} disconnected by {actor.email}",
        actor=actor,
        ip_address=getattr(info, "ip", None),
        user_agent=getattr(info, "user_agent", None),
    )
    db.flush()


def available_repositories(db: Session, *, actor: User) -> list[dict[str, Any]]:
    """Repositories the caller's token can see, annotated with whether they are already tracked."""
    client, connection = client_for(db, actor)
    try:
        repos = client.list_repositories(_token(connection))
    except (GitHubApiError, GitHubAuthError, GitHubRateLimitExceeded) as exc:
        _handle_client_error(db, connection, exc)
        raise  # pragma: no cover
    tracked = {
        row.full_name
        for row in db.execute(
            select(GitHubRepository).where(GitHubRepository.organization_id == actor.organization_id)
        ).scalars().all()
    }
    return [
        {
            "full_name": repo.full_name,
            "owner": repo.owner,
            "name": repo.name,
            "default_branch": repo.default_branch,
            "private": repo.private,
            "description": repo.description,
            "already_tracked": repo.full_name in tracked,
        }
        for repo in repos
    ]


# ---------------------------------------------------------------------------
# project <-> repository
# ---------------------------------------------------------------------------
def _project_for_write(db: Session, actor: User, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_manage_project(project)
    return project


def _project_for_read(db: Session, actor: User, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    return project


def serialize_repository(db: Session, repo: GitHubRepository) -> dict[str, Any]:
    links = db.execute(select(GitHubLink).where(GitHubLink.repository_id == repo.id)).scalars().all()
    project = db.get(Project, repo.project_id)
    cache = repo.activity_cache or {}
    return {
        "id": repo.id,
        "owner": repo.owner,
        "name": repo.name,
        "full_name": repo.full_name,
        "default_branch": repo.default_branch,
        "is_private": repo.is_private,
        "project_id": repo.project_id,
        "project_key": project.key if project else None,
        "last_synced_at": repo.last_synced_at,
        "activity_cached_at": repo.activity_cached_at,
        "commit_count": len(cache.get("commits", [])),
        "pull_request_count": len(cache.get("pull_requests", [])),
    }


def link_repository(db: Session, *, actor: User, project_id: uuid.UUID, full_name: str, info=None) -> GitHubRepository:
    project = _project_for_write(db, actor, project_id)
    if "/" not in full_name:
        raise ValidationError("Repository must be supplied as 'owner/name'")
    existing = db.execute(
        select(GitHubRepository).where(
            GitHubRepository.project_id == project.id, GitHubRepository.full_name == full_name
        )
    ).scalars().first()
    if existing:
        raise ConflictError("This repository is already linked to the project")

    owner, name = full_name.split("/", 1)
    repo = GitHubRepository(
        organization_id=project.organization_id,
        project_id=project.id,
        added_by_id=actor.id,
        owner=owner,
        name=name,
        full_name=full_name,
        default_branch="main",
        is_private=True,
    )
    # enrich from GitHub when a connection exists (best effort: linking must not fail offline)
    connection = _connection(db, actor)
    if connection:
        client = get_client(_mock_references(db, project.id))
        try:
            for item in client.list_repositories(_token(connection)):
                if item.full_name == full_name:
                    repo.default_branch = item.default_branch
                    repo.is_private = item.private
                    break
            else:
                raise ValidationError("Repository not found on your connected GitHub account")
        except GitHubRateLimitExceeded as exc:
            _handle_client_error(db, connection, exc, info)
        except GitHubAuthError as exc:
            _handle_client_error(db, connection, exc, info)

    db.add(repo)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="REPOSITORY_LINKED",
        entity_type="project",
        entity_id=project.id,
        organization_id=project.organization_id,
        summary=f"{actor.full_name} linked repository {full_name} to {project.key}",
        new_value=full_name,
    )
    return repo


def unlink_repository(db: Session, *, actor: User, repository_id: uuid.UUID) -> None:
    repo = db.get(GitHubRepository, repository_id)
    if not repo:
        raise NotFoundError("Repository link not found")
    project = _project_for_write(db, actor, repo.project_id)
    log_activity(
        db,
        actor=actor,
        action="REPOSITORY_UNLINKED",
        entity_type="project",
        entity_id=project.id,
        organization_id=project.organization_id,
        summary=f"{actor.full_name} unlinked repository {repo.full_name} from {project.key}",
        old_value=repo.full_name,
    )
    db.delete(repo)
    db.flush()


def project_repositories(db: Session, *, actor: User, project_id: uuid.UUID) -> list[dict[str, Any]]:
    project = _project_for_read(db, actor, project_id)
    repos = db.execute(
        select(GitHubRepository).where(GitHubRepository.project_id == project.id).order_by(GitHubRepository.created_at)
    ).scalars().all()
    return [serialize_repository(db, repo) for repo in repos]


# ---------------------------------------------------------------------------
# linking & sync
# ---------------------------------------------------------------------------
def _link_payload_from_commit(repo: GitHubRepository, commit: GitHubCommit, source: GitHubLinkSource) -> dict[str, Any]:
    return {
        "link_type": GitHubLinkType.COMMIT,
        "external_id": commit.sha,
        "number": None,
        "title": commit.message.splitlines()[0][:400],
        "url": commit.url,
        "author_login": commit.author_login,
        "state": "committed",
        "committed_at": commit.committed_at,
    }


def _link_payload_from_pr(repo: GitHubRepository, pr: GitHubPullRequest, source: GitHubLinkSource) -> dict[str, Any]:
    state = "merged" if pr.merged else pr.state
    return {
        "link_type": GitHubLinkType.PULL_REQUEST,
        "external_id": f"{repo.full_name}#{pr.number}",
        "number": pr.number,
        "title": pr.title[:400],
        "url": pr.url,
        "author_login": pr.author_login,
        "state": state,
        "review_state": pr.review_state,
        "checks_state": pr.checks_state,
        "mergeable": pr.mergeable,
        "merged_at": pr.merged_at,
        "additions": pr.additions,
        "deletions": pr.deletions,
    }


def _upsert_link(
    db: Session,
    *,
    task: Task,
    repo: GitHubRepository | None,
    payload: dict[str, Any],
    source: GitHubLinkSource,
    actor_id: uuid.UUID | None,
) -> tuple[GitHubLink, bool]:
    stmt = select(GitHubLink).where(
        GitHubLink.task_id == task.id,
        GitHubLink.link_type == payload["link_type"],
        GitHubLink.external_id == payload["external_id"],
    )
    existing = db.execute(stmt).scalars().first()
    if existing:
        for key, value in payload.items():
            setattr(existing, key, value)
        db.flush()
        return existing, False
    link = GitHubLink(
        organization_id=task_org_id(db, task),
        project_id=task.project_id,
        task_id=task.id,
        repository_id=repo.id if repo else None,
        source=source,
        linked_by_id=actor_id,
        **payload,
    )
    db.add(link)
    db.flush()
    return link, True


def task_org_id(db: Session, task: Task) -> uuid.UUID:
    project = db.get(Project, task.project_id)
    return project.organization_id


def _tasks_by_reference(db: Session, project_id: uuid.UUID, refs: set[str]) -> dict[str, Task]:
    """Map ``TP-<short>`` back to tasks of one project (single query, no N+1)."""
    if not refs:
        return {}
    tasks = db.execute(select(Task).where(Task.project_id == project_id)).scalars().all()
    return {str(task.id).replace("-", "")[:8].lower(): task for task in tasks}


def sync_project(db: Session, *, actor: User, project_id: uuid.UUID, info=None) -> dict[str, Any]:
    """Pull recent commits/PRs for every tracked repo, refresh snapshots and auto-link tasks."""
    project = _project_for_read(db, actor, project_id)
    repos = db.execute(
        select(GitHubRepository).where(GitHubRepository.project_id == project.id)
    ).scalars().all()
    if not repos:
        raise ValidationError("No repositories are linked to this project yet")

    client, connection = client_for(db, actor)
    commits_seen = prs_seen = links_created = notifications = 0
    errors: list[str] = []
    for repo in repos:
        try:
            commits = client.list_commits(_token(connection), repo.full_name, limit=30)
            prs = client.list_pull_requests(_token(connection), repo.full_name, limit=30)
        except (GitHubRateLimitExceeded, GitHubAuthError, GitHubApiError) as exc:
            _handle_client_error(db, connection, exc, info)
            errors.append(f"{repo.full_name}: GitHub unavailable")
            continue

        commits_seen += len(commits)
        prs_seen += len(prs)
        repo.activity_cache = {
            "commits": [
                {
                    "sha": commit.sha,
                    "message": commit.message,
                    "author_login": commit.author_login,
                    "committed_at": commit.committed_at.isoformat(),
                    "url": commit.url,
                }
                for commit in commits
            ],
            "pull_requests": [
                {
                    "number": pr.number,
                    "title": pr.title,
                    "state": "merged" if pr.merged else pr.state,
                    "author_login": pr.author_login,
                    "review_state": pr.review_state,
                    "checks_state": pr.checks_state,
                    "url": pr.url,
                    "additions": pr.additions,
                    "deletions": pr.deletions,
                    "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
                }
                for pr in prs
            ],
        }
        repo.activity_cached_at = _now()
        repo.last_synced_at = _now()
        db.flush()

        refs: set[str] = set()
        for commit in commits:
            refs |= set(extract_references(commit.message))
        for pr in prs:
            refs |= set(extract_references(pr.title))
            refs |= set(extract_references(pr.body))
            refs |= set(extract_references(pr.head_ref))
        task_map = _tasks_by_reference(db, project.id, refs)

        for commit in commits:
            for ref in extract_references(commit.message):
                task = task_map.get(ref)
                if not task:
                    continue
                link, created = _upsert_link(
                    db,
                    task=task,
                    repo=repo,
                    payload=_link_payload_from_commit(repo, commit, GitHubLinkSource.SYNC),
                    source=GitHubLinkSource.SYNC,
                    actor_id=actor.id,
                )
                links_created += int(created)

        for pr in prs:
            matched: set[str] = set(extract_references(pr.title)) | set(extract_references(pr.body)) | set(
                extract_references(pr.head_ref)
            )
            for ref in matched:
                task = task_map.get(ref)
                if not task:
                    continue
                link, created = _upsert_link(
                    db,
                    task=task,
                    repo=repo,
                    payload=_link_payload_from_pr(repo, pr, GitHubLinkSource.SYNC),
                    source=GitHubLinkSource.SYNC,
                    actor_id=actor.id,
                )
                links_created += int(created)
                if created and pr.merged:
                    notifications += _notify_pr_merged(db, actor=actor, task=task, pr=pr)
                elif created and pr.review_state == "approved" and not pr.merged:
                    notifications += _notify_pr_ready(db, actor=actor, task=task, pr=pr)

    _record_rate_limit(db, connection, client)
    log_activity(
        db,
        actor=actor,
        action="GITHUB_SYNCED",
        entity_type="project",
        entity_id=project.id,
        organization_id=project.organization_id,
        summary=(
            f"{actor.full_name} synced GitHub activity ({commits_seen} commits, "
            f"{prs_seen} pull requests, {links_created} new links)"
        ),
    )
    return {
        "repositories_synced": len(repos) - len(errors),
        "commits_seen": commits_seen,
        "pull_requests_seen": prs_seen,
        "links_created": links_created,
        "notifications_sent": notifications,
        "rate_limit_remaining": connection.rate_limit_remaining,
        "errors": errors,
    }


def _notify_pr_merged(db: Session, *, actor: User, task: Task, pr: GitHubPullRequest) -> int:
    recipients = project_stakeholder_ids(db, task.project_id)
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.PULL_REQUEST_MERGED,
        title=f"PR #{pr.number} merged for {task.title[:60]}",
        message=f"{pr.author_login or 'Someone'} merged “{pr.title}”. Review the task and update its status.",
        link=f"/tasks?task={task.id}",
        project_id=task.project_id,
    )
    return len(recipients)


def _notify_pr_ready(db: Session, *, actor: User, task: Task, pr: GitHubPullRequest) -> int:
    recipients = project_stakeholder_ids(db, task.project_id)
    create_notifications(
        db,
        user_ids=recipients,
        type_=NotificationType.PULL_REQUEST_READY,
        title=f"PR #{pr.number} approved for {task.title[:60]}",
        message=f"“{pr.title}” is approved and ready to merge.",
        link=f"/tasks?task={task.id}",
        project_id=task.project_id,
    )
    return len(recipients)


def create_manual_link(db: Session, *, actor: User, payload, info=None) -> GitHubLink:
    task = db.get(Task, payload.task_id)
    if not task:
        raise NotFoundError("Task not found")
    perms = Permissions(db, actor)
    perms.assert_can_view_task(task)
    if not perms.can_edit_task(task):
        raise PermissionDeniedError("Only planners and the assignee can link GitHub activity to a task")

    repo = db.get(GitHubRepository, payload.repository_id)
    if not repo or repo.project_id != task.project_id:
        raise ValidationError("The repository is not linked to this task's project")

    client, connection = client_for(db, actor)
    try:
        if payload.link_type == GitHubLinkType.PULL_REQUEST:
            number = int(payload.identifier.lstrip("#"))
            pr = client.get_pull_request(_token(connection), repo.full_name, number)
            link, _ = _upsert_link(
                db,
                task=task,
                repo=repo,
                payload=_link_payload_from_pr(repo, pr, GitHubLinkSource.MANUAL),
                source=GitHubLinkSource.MANUAL,
                actor_id=actor.id,
            )
        else:
            commits = client.list_commits(_token(connection), repo.full_name, limit=100)
            match = next((c for c in commits if c.sha.startswith(payload.identifier)), None)
            if not match:
                raise NotFoundError("Commit not found in the repository's recent history")
            link, _ = _upsert_link(
                db,
                task=task,
                repo=repo,
                payload=_link_payload_from_commit(repo, match, GitHubLinkSource.MANUAL),
                source=GitHubLinkSource.MANUAL,
                actor_id=actor.id,
            )
    except (GitHubApiError, GitHubAuthError, GitHubRateLimitExceeded) as exc:
        _handle_client_error(db, connection, exc, info)
        raise  # pragma: no cover

    _record_rate_limit(db, connection, client)
    log_activity(
        db,
        actor=actor,
        action="GITHUB_LINKED",
        entity_type="task",
        entity_id=task.id,
        organization_id=repo.organization_id,
        summary=f"{actor.full_name} linked {payload.link_type.value.lower()} {payload.identifier} to “{task.title}”",
        new_value=f"{repo.full_name}:{payload.identifier}",
    )
    return link


def delete_link(db: Session, *, actor: User, link_id: uuid.UUID) -> None:
    link = db.get(GitHubLink, link_id)
    if not link:
        raise NotFoundError("Link not found")
    task = db.get(Task, link.task_id)
    if not task:
        raise NotFoundError("Task not found")
    Permissions(db, actor).assert_can_edit_task(task)
    db.delete(link)
    db.flush()


def serialize_link(link: GitHubLink) -> dict[str, Any]:
    return {
        "id": link.id,
        "task_id": link.task_id,
        "link_type": link.link_type,
        "external_id": link.external_id,
        "number": link.number,
        "title": link.title,
        "url": link.url,
        "author_login": link.author_login,
        "state": link.state,
        "review_state": link.review_state,
        "checks_state": link.checks_state,
        "mergeable": link.mergeable,
        "merged_at": link.merged_at,
        "additions": link.additions,
        "deletions": link.deletions,
        "committed_at": link.committed_at,
        "source": link.source.value,
        "created_at": link.created_at,
    }


def task_detail(db: Session, *, actor: User, task_id: uuid.UUID) -> dict[str, Any]:
    task = db.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found")
    Permissions(db, actor).assert_can_view_task(task)

    links = db.execute(
        select(GitHubLink).where(GitHubLink.task_id == task.id).order_by(GitHubLink.created_at.desc())
    ).scalars().all()
    linked_ids = {(link.link_type, link.external_id) for link in links}
    ref = str(task.id).replace("-", "")[:8].lower()

    suggestions: list[dict[str, Any]] = []
    last_synced = None
    repos = db.execute(
        select(GitHubRepository).where(GitHubRepository.project_id == task.project_id)
    ).scalars().all()
    for repo in repos:
        cache = repo.activity_cache or {}
        if repo.activity_cached_at and (last_synced is None or repo.activity_cached_at > last_synced):
            last_synced = repo.activity_cached_at
        for commit in cache.get("commits", []):
            if ref in extract_references(commit.get("message")):
                key = (GitHubLinkType.COMMIT, commit["sha"])
                if key in linked_ids:
                    continue
                suggestions.append(
                    {
                        "link_type": GitHubLinkType.COMMIT,
                        "external_id": commit["sha"],
                        "repository_id": repo.id,
                        "repository": repo.full_name,
                        "number": None,
                        "title": commit["message"].splitlines()[0][:400],
                        "url": commit["url"],
                        "author_login": commit.get("author_login"),
                        "reason": f"Commit message references {task_reference(task)} in {repo.full_name}",
                    }
                )
        for pr in cache.get("pull_requests", []):
            if ref in extract_references(pr.get("title")):
                key = (GitHubLinkType.PULL_REQUEST, f"{repo.full_name}#{pr['number']}")
                if key in linked_ids:
                    continue
                suggestions.append(
                    {
                        "link_type": GitHubLinkType.PULL_REQUEST,
                        "external_id": f"{repo.full_name}#{pr['number']}",
                        "repository_id": repo.id,
                        "repository": repo.full_name,
                        "number": pr["number"],
                        "title": pr["title"][:400],
                        "url": pr["url"],
                        "author_login": pr.get("author_login"),
                        "reason": f"Pull request title references {task_reference(task)} in {repo.full_name}",
                    }
                )

    pr_links = [link for link in links if link.link_type == GitHubLinkType.PULL_REQUEST]
    summary = {
        "open": sum(1 for link in pr_links if link.state == "open"),
        "merged": sum(1 for link in pr_links if link.state == "merged"),
        "approved": sum(1 for link in pr_links if link.review_state == "approved"),
        "changes_requested": sum(1 for link in pr_links if link.review_state == "changes_requested"),
        "checks_failing": sum(1 for link in pr_links if link.checks_state == "failure"),
    }
    return {
        "task_id": task.id,
        "task_reference": task_reference(task),
        "links": [serialize_link(link) for link in links],
        "suggestions": suggestions[:20],
        "pull_request_summary": summary,
        "last_synced_at": last_synced,
    }


def project_activity(db: Session, *, actor: User, project_id: uuid.UUID) -> dict[str, Any]:
    project = _project_for_read(db, actor, project_id)
    repos = db.execute(
        select(GitHubRepository).where(GitHubRepository.project_id == project.id)
    ).scalars().all()

    commits: list[dict[str, Any]] = []
    prs: list[dict[str, Any]] = []
    last_synced = None
    for repo in repos:
        cache = repo.activity_cache or {}
        if repo.activity_cached_at and (last_synced is None or repo.activity_cached_at > last_synced):
            last_synced = repo.activity_cached_at
        for commit in cache.get("commits", []):
            commits.append({**commit, "repository": repo.full_name})
        for pr in cache.get("pull_requests", []):
            prs.append({**pr, "repository": repo.full_name})

    commits.sort(key=lambda item: item.get("committed_at") or "", reverse=True)
    prs.sort(key=lambda item: item.get("merged_at") or item.get("url") or "", reverse=True)

    links = db.execute(select(GitHubLink).where(GitHubLink.project_id == project.id)).scalars().all()
    summary = {
        "repositories": len(repos),
        "commits": len(commits),
        "pull_requests": len(prs),
        "merged_pull_requests": sum(1 for pr in prs if pr.get("state") == "merged"),
        "open_pull_requests": sum(1 for pr in prs if pr.get("state") == "open"),
        "approved_pull_requests": sum(1 for pr in prs if pr.get("review_state") == "approved"),
        "failing_checks": sum(1 for pr in prs if pr.get("checks_state") == "failure"),
        "linked_commits": sum(1 for link in links if link.link_type == GitHubLinkType.COMMIT),
        "linked_pull_requests": sum(1 for link in links if link.link_type == GitHubLinkType.PULL_REQUEST),
        "contributors": len({c.get("author_login") for c in commits if c.get("author_login")}),
    }
    stale = True
    if last_synced:
        stale = (_now() - _as_utc(last_synced)) > STALE_AFTER
    return {
        "project_id": project.id,
        "repositories": [serialize_repository(db, repo) for repo in repos],
        "recent_commits": commits[:20],
        "recent_pull_requests": prs[:20],
        "summary": summary,
        "last_synced_at": last_synced,
        "stale": stale,
    }


# ---------------------------------------------------------------------------
# webhooks
# ---------------------------------------------------------------------------
def handle_webhook(db: Session, event: str, payload: dict[str, Any], delivery_id: str | None = None) -> dict[str, Any]:
    """Process a verified GitHub webhook. Signature verification happens in the router."""
    repo_full_name = (payload.get("repository") or {}).get("full_name")
    if not repo_full_name:
        return {"handled": False, "reason": "payload has no repository"}

    repo = db.execute(
        select(GitHubRepository).where(GitHubRepository.full_name == repo_full_name)
    ).scalars().first()
    if not repo:
        return {"handled": False, "reason": f"repository {repo_full_name} is not linked to a project"}

    project = db.get(Project, repo.project_id)
    links_created = 0
    matched_refs: set[str] = set()

    if event == "push":
        for commit in payload.get("commits", []):
            refs = set(extract_references(commit.get("message")))
            matched_refs |= refs
            task_map = _tasks_by_reference(db, project.id, refs)
            for ref in refs:
                task = task_map.get(ref)
                if not task:
                    continue
                commit_dto = GitHubCommit(
                    sha=commit.get("id", ""),
                    message=commit.get("message") or "",
                    author_login=(commit.get("author") or {}).get("username"),
                    committed_at=_parse_iso(commit.get("timestamp")),
                    url=commit.get("url") or "",
                )
                _, created = _upsert_link(
                    db,
                    task=task,
                    repo=repo,
                    payload=_link_payload_from_commit(repo, commit_dto, GitHubLinkSource.WEBHOOK),
                    source=GitHubLinkSource.WEBHOOK,
                    actor_id=None,
                )
                links_created += int(created)

    elif event == "pull_request":
        pr_payload = payload.get("pull_request") or {}
        text = " ".join(
            filter(
                None,
                [
                    pr_payload.get("title"),
                    pr_payload.get("body"),
                    (pr_payload.get("head") or {}).get("ref"),
                ],
            )
        )
        refs = set(extract_references(text))
        matched_refs |= refs
        task_map = _tasks_by_reference(db, project.id, refs)
        pr = GitHubPullRequest(
            number=pr_payload.get("number") or 0,
            title=pr_payload.get("title") or "",
            body=pr_payload.get("body"),
            state=pr_payload.get("state") or "open",
            merged=bool(pr_payload.get("merged") or pr_payload.get("merged_at")),
            author_login=(pr_payload.get("user") or {}).get("login"),
            head_ref=(pr_payload.get("head") or {}).get("ref") or "",
            base_ref=(pr_payload.get("base") or {}).get("ref") or "",
            url=pr_payload.get("html_url") or "",
            created_at=_parse_iso(pr_payload.get("created_at")),
            merged_at=_parse_iso(pr_payload.get("merged_at")) if pr_payload.get("merged_at") else None,
            review_state=pr_payload.get("review_state"),
            checks_state=pr_payload.get("checks_state"),
            mergeable=pr_payload.get("mergeable"),
        )
        for ref in refs:
            task = task_map.get(ref)
            if not task:
                continue
            _, created = _upsert_link(
                db,
                task=task,
                repo=repo,
                payload=_link_payload_from_pr(repo, pr, GitHubLinkSource.WEBHOOK),
                source=GitHubLinkSource.WEBHOOK,
                actor_id=None,
            )
            links_created += int(created)

    repo.last_synced_at = _now()
    db.flush()
    log_activity(
        db,
        actor=None,
        action="GITHUB_WEBHOOK",
        entity_type="project",
        entity_id=project.id,
        organization_id=project.organization_id,
        summary=f"GitHub {event} event processed for {repo_full_name} ({links_created} new link(s))",
    )
    logger.info(
        "github webhook processed",
        extra={
            "event": event,
            "repository": repo_full_name,
            "delivery_id": delivery_id,
            "links_created": links_created,
            "matched_refs": sorted(matched_refs),
        },
    )
    return {"handled": True, "links_created": links_created, "matched_references": sorted(matched_refs)}


def _parse_iso(value: str | None) -> datetime:
    if not value:
        return _now()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:  # pragma: no cover
        return _now()


def activity_cache_json(repo: GitHubRepository) -> str:  # pragma: no cover - debugging helper
    return json.dumps(repo.activity_cache or {})
