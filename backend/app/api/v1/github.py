"""GitHub integration endpoints + signed webhook receiver."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid

from fastapi import APIRouter, Header, Request, status

from app.api.deps import CurrentUser, DbSession, RequestInfoDep, enforce_rate_limit
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.logging import get_logger
from app.models.enums import SecurityEventType
from app.schemas.common import Message
from app.schemas.github import (
    GitHubAvailableRepository,
    GitHubConnectRequest,
    GitHubConnectionStatus,
    GitHubLinkCreate,
    GitHubLinkOut,
    GitHubRepositoryOut,
    ProjectActivity,
    SyncResult,
    TaskGitHubDetail,
)
from app.services import github_service
from app.services.security_audit import log_security_event

router = APIRouter(prefix="/github", tags=["GitHub"])
project_router = APIRouter(prefix="/projects", tags=["GitHub"])
webhook_router = APIRouter(prefix="/webhooks", tags=["GitHub"])
logger = get_logger("github.api")


# ---------------------------------------------------------------------------
# connection
# ---------------------------------------------------------------------------
@router.get("/status", response_model=GitHubConnectionStatus)
def github_status(db: DbSession, user: CurrentUser):
    """Connection state, tracked repository count and the cached rate-limit budget."""
    return github_service.connection_status(db, user)


@router.post("/connect", response_model=GitHubConnectionStatus, status_code=status.HTTP_201_CREATED)
def connect_github(
    payload: GitHubConnectRequest, db: DbSession, user: CurrentUser, info: RequestInfoDep
):
    """Validate a personal access token and store it encrypted.

    The token is never returned again - only `github_login`, scopes and timestamps.
    """
    enforce_rate_limit("github_connect", f"{info.ip}:{user.id}", limit=10, window=300)
    connection = github_service.connect(db, actor=user, token=payload.token, info=info)
    db.commit()
    return github_service.connection_status(db, user)


@router.delete("/disconnect", response_model=Message)
def disconnect_github(db: DbSession, user: CurrentUser, info: RequestInfoDep):
    github_service.disconnect(db, actor=user, info=info)
    db.commit()
    return Message(detail="GitHub account disconnected and stored token destroyed")


@router.get("/repositories", response_model=list[GitHubAvailableRepository])
def list_available_repositories(db: DbSession, user: CurrentUser):
    """Repositories visible to the caller's token (rate-limit aware, 429 when exhausted)."""
    repos = github_service.available_repositories(db, actor=user)
    db.commit()  # persists refreshed rate-limit counters
    return repos


# ---------------------------------------------------------------------------
# project repositories
# ---------------------------------------------------------------------------
@project_router.get("/{project_id}/repositories", response_model=list[GitHubRepositoryOut])
def list_project_repositories(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    return github_service.project_repositories(db, actor=user, project_id=project_id)


@project_router.post(
    "/{project_id}/repositories", response_model=GitHubRepositoryOut, status_code=status.HTTP_201_CREATED
)
def link_project_repository(
    project_id: uuid.UUID,
    payload: dict,
    db: DbSession,
    user: CurrentUser,
    info: RequestInfoDep,
):
    """Associate a repository (`owner/name`) with a project. Project manager or admin only."""
    full_name = (payload or {}).get("full_name")
    if not full_name or not isinstance(full_name, str):
        from app.core.exceptions import ValidationError

        raise ValidationError("full_name is required, e.g. 'northwind/aurora-commerce'")
    repo = github_service.link_repository(
        db, actor=user, project_id=project_id, full_name=full_name.strip(), info=info
    )
    db.commit()
    return github_service.serialize_repository(db, repo)


@project_router.delete("/{project_id}/repositories/{repository_id}", response_model=Message)
def unlink_project_repository(
    project_id: uuid.UUID, repository_id: uuid.UUID, db: DbSession, user: CurrentUser
):
    github_service.unlink_repository(db, actor=user, repository_id=repository_id)
    db.commit()
    return Message(detail="Repository unlinked from project")


@project_router.get("/{project_id}/github/activity", response_model=ProjectActivity)
def project_github_activity(project_id: uuid.UUID, db: DbSession, user: CurrentUser):
    """Repository activity for the project dashboard (served from the last snapshot)."""
    return github_service.project_activity(db, actor=user, project_id=project_id)


@project_router.post("/{project_id}/github/sync", response_model=SyncResult)
def sync_project_github(
    project_id: uuid.UUID, db: DbSession, user: CurrentUser, info: RequestInfoDep
):
    """Fetch fresh commits/PRs for the linked repositories and auto-link tasks."""
    enforce_rate_limit("github_sync", f"{user.id}", limit=12, window=300)
    result = github_service.sync_project(db, actor=user, project_id=project_id, info=info)
    db.commit()
    return result


# ---------------------------------------------------------------------------
# task links
# ---------------------------------------------------------------------------
@router.get("/tasks/{task_id}", response_model=TaskGitHubDetail)
def task_github(task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    """Linked commits/PRs for a task plus suggestions found in the synced snapshots."""
    return github_service.task_detail(db, actor=user, task_id=task_id)


@router.post("/links", response_model=GitHubLinkOut, status_code=status.HTTP_201_CREATED)
def create_link(payload: GitHubLinkCreate, db: DbSession, user: CurrentUser, info: RequestInfoDep):
    link = github_service.create_manual_link(db, actor=user, payload=payload, info=info)
    db.commit()
    return github_service.serialize_link(link)


@router.delete("/links/{link_id}", response_model=Message)
def delete_link(link_id: uuid.UUID, db: DbSession, user: CurrentUser):
    github_service.delete_link(db, actor=user, link_id=link_id)
    db.commit()
    return Message(detail="Link removed")


# ---------------------------------------------------------------------------
# webhooks
# ---------------------------------------------------------------------------
def verify_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    """GitHub signs the raw body with HMAC-SHA256: `sha256=<hex>`."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.split("=", 1)[1].strip())


@webhook_router.post("/github")
async def github_webhook(
    request: Request,
    db: DbSession,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    x_github_event: str | None = Header(default=None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(default=None, alias="X-GitHub-Delivery"),
):
    """Receive push / pull_request events. Unsigned or tampered payloads are rejected (401)."""
    raw_body = await request.body()
    if not verify_signature(raw_body, x_hub_signature_256, settings.GITHUB_WEBHOOK_SECRET):
        # attribute the attempt to the tenant that owns the repository, when it is linked,
        # so the affected administrators see it in their audit trail
        organization_id = None
        repo_name = None
        try:
            probe = json.loads(raw_body or b"{}")
            repo_name = (probe.get("repository") or {}).get("full_name")
        except json.JSONDecodeError:
            probe = {}
        if repo_name:
            from sqlalchemy import select

            from app.models.github import GitHubRepository

            repo = db.execute(
                select(GitHubRepository).where(GitHubRepository.full_name == repo_name)
            ).scalars().first()
            if repo:
                organization_id = repo.organization_id
        log_security_event(
            db,
            SecurityEventType.GITHUB_WEBHOOK_REJECTED,
            "Rejected GitHub webhook with an invalid HMAC signature",
            organization_id=organization_id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"event": x_github_event, "delivery": x_github_delivery, "repository": repo_name},
        )
        db.commit()
        raise AuthenticationError("Invalid webhook signature")

    try:
        payload = json.loads(raw_body or b"{}")
    except json.JSONDecodeError:
        raise AuthenticationError("Malformed webhook payload")

    event = (x_github_event or "").lower()
    if event not in {"push", "pull_request"}:
        return {"handled": False, "reason": f"event '{event}' is ignored"}

    result = github_service.handle_webhook(
        db, event=event, payload=payload, delivery_id=x_github_delivery
    )
    db.commit()
    return result
