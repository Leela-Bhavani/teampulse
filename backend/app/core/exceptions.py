"""Domain-level exceptions mapped to HTTP responses in main.py."""
from __future__ import annotations

from typing import Any, Optional


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: Optional[Any] = None, headers: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details
        self.headers = headers or {}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class AuthenticationError(AppError):
    status_code = 401
    code = "unauthorized"


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"


class DependencyCycleError(ConflictError):
    code = "dependency_cycle"


class RateLimitError(AppError):
    """429 with a Retry-After header so clients can back off deterministically."""

    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, *, retry_after: int = 60, details: Optional[Any] = None):
        super().__init__(message, details=details, headers={"Retry-After": str(retry_after)})
        self.retry_after = retry_after


class IntegrationError(AppError):
    """Upstream (third-party API) failure that is not the caller's fault."""

    status_code = 502
    code = "integration_error"


class IntegrationRateLimitError(RateLimitError):
    code = "github_rate_limited"


class IntegrationAuthError(AppError):
    status_code = 401
    code = "integration_auth_failed"
