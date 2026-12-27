"""GitHub REST API client with a deterministic offline implementation.

Two implementations behind one interface:

``LiveGitHubClient``
    Talks to the official GitHub REST API (``https://api.github.com``) with a user-supplied
    personal access token. Handles conditional requests (ETag), rate-limit headers and
    token-scope errors. **Only used when an operator sets ``GITHUB_API_MODE=live``** and
    authorises the integration - the default is ``mock`` so nothing external is contacted.

``MockGitHubClient``
    Same contract, deterministic fixtures, no network. This is what the automated tests and the
    demo environment exercise, so the whole feature is verifiable without touching a real
    GitHub account.

Both raise the same typed errors, so services never branch on the mode.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("github.client")

#: task reference convention embedded in commit messages / PR titles: `TP-1a2b3c4d`
TASK_REFERENCE_PATTERN = re.compile(r"\bTP-([0-9a-f]{8})\b", re.IGNORECASE)


class GitHubApiError(Exception):
    """Upstream failure (network, 5xx, malformed payload)."""


class GitHubAuthError(GitHubApiError):
    """401/403 - the token is invalid, expired or lacks scopes."""


class GitHubRateLimitExceeded(GitHubApiError):
    def __init__(self, message: str, *, reset_at: datetime | None = None, retry_after: int = 60):
        super().__init__(message)
        self.reset_at = reset_at
        self.retry_after = retry_after


@dataclass(slots=True)
class GitHubRateLimit:
    limit: int = 5000
    remaining: int = 5000
    reset_at: datetime | None = None

    @property
    def exhausted(self) -> bool:
        return self.remaining <= settings.GITHUB_RATE_LIMIT_FLOOR


@dataclass(slots=True)
class GitHubAccount:
    login: str
    id: str
    name: str | None = None
    scopes: str | None = None


@dataclass(slots=True)
class GitHubRepositoryInfo:
    owner: str
    name: str
    full_name: str
    default_branch: str = "main"
    private: bool = False
    html_url: str | None = None
    description: str | None = None


@dataclass(slots=True)
class GitHubCommit:
    sha: str
    message: str
    author_login: str | None
    committed_at: datetime
    url: str
    additions: int | None = None
    deletions: int | None = None


@dataclass(slots=True)
class GitHubPullRequest:
    number: int
    title: str
    body: str | None
    state: str  # open | closed
    merged: bool
    author_login: str | None
    head_ref: str
    base_ref: str
    url: str
    created_at: datetime
    merged_at: datetime | None = None
    review_state: str | None = None  # approved | changes_requested | pending | none
    checks_state: str | None = None  # success | failure | pending | none
    mergeable: bool | None = None
    additions: int | None = None
    deletions: int | None = None


@dataclass(slots=True)
class GitHubActivity:
    """Bundle returned by the sync path (one repo)."""

    repository: str
    commits: list[GitHubCommit] = field(default_factory=list)
    pull_requests: list[GitHubPullRequest] = field(default_factory=list)
    rate_limit: GitHubRateLimit | None = None


class GitHubClient(Protocol):
    mode: str

    def get_account(self, token: str) -> GitHubAccount: ...

    def list_repositories(self, token: str) -> list[GitHubRepositoryInfo]: ...

    def list_commits(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubCommit]: ...

    def list_pull_requests(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubPullRequest]: ...

    def get_pull_request(self, token: str, full_name: str, number: int) -> GitHubPullRequest: ...

    def rate_limit(self, token: str) -> GitHubRateLimit: ...


# ---------------------------------------------------------------------------
# Live client (official REST API)
# ---------------------------------------------------------------------------
class LiveGitHubClient:
    """Minimal, rate-limit-aware GitHub REST v3 client."""

    mode = "live"

    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.GITHUB_API_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.GITHUB_API_TIMEOUT_SECONDS
        self._etags: dict[str, tuple[str, Any]] = {}
        self._last_rate_limit = GitHubRateLimit()

    # -- internals ---------------------------------------------------------
    def _headers(self, token: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TeamPulse/1.1 (+https://github.com)",
        }
        if extra:
            headers.update(extra)
        return headers

    def _update_rate_limit(self, response: httpx.Response) -> None:
        remaining = response.headers.get("x-ratelimit-remaining")
        limit = response.headers.get("x-ratelimit-limit")
        reset = response.headers.get("x-ratelimit-reset")
        self._last_rate_limit = GitHubRateLimit(
            limit=int(limit) if limit else self._last_rate_limit.limit,
            remaining=int(remaining) if remaining else self._last_rate_limit.remaining,
            reset_at=(
                datetime.fromtimestamp(int(reset), tz=timezone.utc)
                if reset
                else self._last_rate_limit.reset_at
            ),
        )

    def _request(self, token: str, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        cache_key = f"{url}?{sorted((params or {}).items())}"
        extra: dict[str, str] = {}
        cached = self._etags.get(cache_key)
        if cached:
            extra["If-None-Match"] = cached[0]

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(url, params=params, headers=self._headers(token, extra))
        except httpx.HTTPError as exc:  # network/DNS/timeout
            raise GitHubApiError(f"GitHub request failed: {exc.__class__.__name__}") from exc

        self._update_rate_limit(response)

        if response.status_code == 304 and cached:
            return cached[1]

        if response.status_code in (401, 403):
            body = response.text.lower()
            if "rate limit" in body or response.headers.get("x-ratelimit-remaining") == "0":
                reset_at = self._last_rate_limit.reset_at
                retry_after = max(
                    1,
                    int((reset_at - datetime.now(timezone.utc)).total_seconds())
                    if reset_at
                    else int(response.headers.get("retry-after", "60")),
                )
                raise GitHubRateLimitExceeded(
                    "GitHub API rate limit exceeded", reset_at=reset_at, retry_after=retry_after
                )
            raise GitHubAuthError("GitHub rejected the token (check scopes and expiry)")

        if response.status_code == 429:
            retry_after = int(response.headers.get("retry-after", "60"))
            raise GitHubRateLimitExceeded(
                "GitHub secondary rate limit hit", retry_after=retry_after
            )

        if response.status_code == 404:
            raise GitHubApiError("Repository or resource not found on GitHub")

        if response.status_code >= 500:
            raise GitHubApiError(f"GitHub is unavailable (HTTP {response.status_code})")

        if response.status_code >= 400:
            raise GitHubApiError(f"GitHub request failed (HTTP {response.status_code})")

        payload = response.json()
        etag = response.headers.get("etag")
        if etag:
            self._etags[cache_key] = (etag, payload)
        return payload

    # -- interface ---------------------------------------------------------
    def get_account(self, token: str) -> GitHubAccount:
        data = self._request(token, "/user")
        return GitHubAccount(
            login=data["login"], id=str(data["id"]), name=data.get("name"), scopes=None
        )

    def list_repositories(self, token: str) -> list[GitHubRepositoryInfo]:
        data = self._request(token, "/user/repos", {"per_page": 100, "sort": "updated", "affiliation": "owner,collaborator,organization_member"})
        return [
            GitHubRepositoryInfo(
                owner=repo["owner"]["login"],
                name=repo["name"],
                full_name=repo["full_name"],
                default_branch=repo.get("default_branch") or "main",
                private=bool(repo.get("private")),
                html_url=repo.get("html_url"),
                description=repo.get("description"),
            )
            for repo in data
        ]

    def list_commits(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubCommit]:
        data = self._request(token, f"/repos/{full_name}/commits", {"per_page": min(limit, 100)})
        commits = []
        for item in data:
            commit = item.get("commit", {})
            commits.append(
                GitHubCommit(
                    sha=item["sha"],
                    message=(commit.get("message") or "")[:2000],
                    author_login=(item.get("author") or {}).get("login"),
                    committed_at=_parse_dt(commit.get("author", {}).get("date")),
                    url=item.get("html_url") or "",
                )
            )
        return commits

    def list_pull_requests(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubPullRequest]:
        data = self._request(
            token, f"/repos/{full_name}/pulls", {"state": "all", "per_page": min(limit, 100), "sort": "updated", "direction": "desc"}
        )
        return [self._pr_payload(token, full_name, item) for item in data]

    def get_pull_request(self, token: str, full_name: str, number: int) -> GitHubPullRequest:
        item = self._request(token, f"/repos/{full_name}/pulls/{number}")
        return self._pr_payload(token, full_name, item)

    def _pr_payload(self, token: str, full_name: str, item: dict[str, Any]) -> GitHubPullRequest:
        reviews: list[dict[str, Any]] = []
        checks_state = None
        try:
            reviews = self._request(token, f"/repos/{full_name}/pulls/{item['number']}/reviews", {"per_page": 100})
            status = self._request(token, f"/repos/{full_name}/commits/{item['head']['sha']}/status")
            checks_state = (status.get("state") or "pending").lower()
        except GitHubApiError:  # reviews/status are best-effort - never fail the whole sync
            pass
        review_state = _derive_review_state(reviews)
        return GitHubPullRequest(
            number=item["number"],
            title=item.get("title") or "",
            body=item.get("body"),
            state=item.get("state") or "open",
            merged=bool(item.get("merged_at") or item.get("merged")),
            author_login=(item.get("user") or {}).get("login"),
            head_ref=(item.get("head") or {}).get("ref") or "",
            base_ref=(item.get("base") or {}).get("ref") or "",
            url=item.get("html_url") or "",
            created_at=_parse_dt(item.get("created_at")),
            merged_at=_parse_dt(item.get("merged_at")) if item.get("merged_at") else None,
            review_state=review_state,
            checks_state=checks_state,
            mergeable=item.get("mergeable"),
            additions=item.get("additions"),
            deletions=item.get("deletions"),
        )

    def rate_limit(self, token: str) -> GitHubRateLimit:
        self._request(token, "/rate_limit")
        return self._last_rate_limit


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _derive_review_state(reviews: list[dict[str, Any]]) -> str:
    """Collapse GitHub's per-review verdicts into one team-facing status."""
    if not reviews:
        return "pending"
    latest: dict[str, str] = {}
    for review in reviews:
        user = (review.get("user") or {}).get("login") or "unknown"
        if review.get("state") in ("APPROVED", "CHANGES_REQUESTED"):
            latest[user] = review["state"]
    if not latest:
        return "pending"
    if any(state == "CHANGES_REQUESTED" for state in latest.values()):
        return "changes_requested"
    return "approved"


# ---------------------------------------------------------------------------
# Mock client (default) - deterministic, offline, no external account touched
# ---------------------------------------------------------------------------
MOCK_REPOSITORIES = [
    GitHubRepositoryInfo(owner="northwind", name="aurora-commerce", full_name="northwind/aurora-commerce", default_branch="main", private=True, description="Storefront web app"),
    GitHubRepositoryInfo(owner="northwind", name="checkout-service", full_name="northwind/checkout-service", default_branch="main", private=True, description="Payments and checkout APIs"),
    GitHubRepositoryInfo(owner="northwind", name="seller-analytics", full_name="northwind/seller-analytics", default_branch="develop", private=True, description="Seller reporting pipelines"),
    GitHubRepositoryInfo(owner="northwind", name="design-system", full_name="northwind/design-system", default_branch="main", private=False, description="Shared UI primitives"),
]

_MOCK_AUTHORS = ["sara.khan", "vikram.iyer", "isha.gupta", "daniel.fernandes", "tanvi.desai"]
_MOCK_COMMIT_TEMPLATES = [
    ("feat: {subject} [TP-{ref}]", "success"),
    ("fix: {subject} (TP-{ref})", "success"),
    ("chore: bump dependencies", "pending"),
    ("test: cover {subject} TP-{ref}", "success"),
    ("refactor: tidy {subject}", "failure"),
]


@dataclass(slots=True)
class MockTaskReference:
    """Injected by the service layer so fixtures can reference real task short ids."""

    ref: str
    subject: str
    pr_number: int
    pr_title: str
    pr_state: str = "open"
    merged: bool = False
    review_state: str = "approved"
    checks_state: str = "success"


class MockGitHubClient:
    """Deterministic stand-in for the GitHub API.

    Behaviour knobs (via token content) let tests exercise the failure paths:
      * token ``bad-token``      -> GitHubAuthError
      * token ``ratelimit-...``  -> GitHubRateLimitExceeded
    """

    mode = "mock"

    def __init__(self, references: list[MockTaskReference] | None = None):
        self.references = references or []

    def _check_token(self, token: str) -> None:
        if not token or token == "bad-token":
            raise GitHubAuthError("GitHub rejected the token (mock: invalid token)")
        if token.startswith("ratelimit"):
            raise GitHubRateLimitExceeded(
                "GitHub API rate limit exceeded (mock)",
                reset_at=datetime.now(timezone.utc) + timedelta(minutes=10),
                retry_after=600,
            )

    def get_account(self, token: str) -> GitHubAccount:
        self._check_token(token)
        return GitHubAccount(
            login="teampulse-demo-dev",
            id="424242",
            name="TeamPulse Demo Developer",
            scopes="repo, read:user",
        )

    def list_repositories(self, token: str) -> list[GitHubRepositoryInfo]:
        self._check_token(token)
        return list(MOCK_REPOSITORIES)

    def list_commits(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubCommit]:
        self._check_token(token)
        self._assert_repo(full_name)
        now = datetime.now(timezone.utc)
        commits: list[GitHubCommit] = []
        refs = self.references or [MockTaskReference("deadbeef", "wire up feature", 1, "Wire up feature")]
        for index, ref in enumerate(refs):
            template, _ = _MOCK_COMMIT_TEMPLATES[index % len(_MOCK_COMMIT_TEMPLATES)]
            message = template.format(subject=ref.subject, ref=ref.ref)
            sha = hashlib.sha1(f"{full_name}:{index}:{ref.ref}".encode()).hexdigest()
            commits.append(
                GitHubCommit(
                    sha=sha,
                    message=message,
                    author_login=_MOCK_AUTHORS[index % len(_MOCK_AUTHORS)],
                    committed_at=now - timedelta(days=index, hours=2),
                    url=f"https://github.com/{full_name}/commit/{sha}",
                    additions=20 + index * 7,
                    deletions=4 + index,
                )
            )
        return commits[:limit]

    def list_pull_requests(self, token: str, full_name: str, *, limit: int = 30) -> list[GitHubPullRequest]:
        self._check_token(token)
        self._assert_repo(full_name)
        now = datetime.now(timezone.utc)
        refs = self.references or [MockTaskReference("deadbeef", "wire up feature", 1, "Wire up feature")]
        prs: list[GitHubPullRequest] = []
        for index, ref in enumerate(refs):
            merged = ref.merged or ref.pr_state == "merged"
            prs.append(
                GitHubPullRequest(
                    number=ref.pr_number,
                    title=f"{ref.pr_title} [TP-{ref.ref}]",
                    body=f"Implements {ref.subject}",
                    state="closed" if merged or ref.pr_state == "closed" else "open",
                    merged=merged,
                    author_login=_MOCK_AUTHORS[index % len(_MOCK_AUTHORS)],
                    head_ref=f"feature/TP-{ref.ref}",
                    base_ref="main",
                    url=f"https://github.com/{full_name}/pull/{ref.pr_number}",
                    created_at=now - timedelta(days=index + 1),
                    merged_at=now - timedelta(hours=index + 1) if merged else None,
                    review_state=ref.review_state,
                    checks_state=ref.checks_state,
                    mergeable=True,
                    additions=120 + index * 11,
                    deletions=30 + index * 3,
                )
            )
        return prs[:limit]

    def get_pull_request(self, token: str, full_name: str, number: int) -> GitHubPullRequest:
        for pr in self.list_pull_requests(token, full_name, limit=100):
            if pr.number == number:
                return pr
        raise GitHubApiError("Pull request not found on GitHub")

    def rate_limit(self, token: str) -> GitHubRateLimit:
        self._check_token(token)
        return GitHubRateLimit(limit=5000, remaining=4990, reset_at=datetime.now(timezone.utc) + timedelta(hours=1))

    def _assert_repo(self, full_name: str) -> None:
        if not any(repo.full_name == full_name for repo in MOCK_REPOSITORIES):
            raise GitHubApiError("Repository not found on GitHub (mock)")


def get_client(references: list[MockTaskReference] | None = None) -> GitHubClient:
    """Factory honouring ``GITHUB_API_MODE``. ``live`` requires explicit operator opt-in."""
    if settings.GITHUB_API_MODE.lower() == "live":
        return LiveGitHubClient()
    return MockGitHubClient(references)
