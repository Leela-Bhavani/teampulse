"""GitHub integration package: provider clients and shared DTOs."""
from app.services.github.client import (
    TASK_REFERENCE_PATTERN,
    GitHubAccount,
    GitHubApiError,
    GitHubAuthError,
    GitHubClient,
    GitHubCommit,
    GitHubPullRequest,
    GitHubRateLimit,
    GitHubRateLimitExceeded,
    GitHubRepositoryInfo,
    MockTaskReference,
    get_client,
)

__all__ = [
    "TASK_REFERENCE_PATTERN",
    "GitHubAccount",
    "GitHubApiError",
    "GitHubAuthError",
    "GitHubClient",
    "GitHubCommit",
    "GitHubPullRequest",
    "GitHubRateLimit",
    "GitHubRateLimitExceeded",
    "GitHubRepositoryInfo",
    "MockTaskReference",
    "get_client",
]
