"""Reusable FastAPI dependencies: DB session, authenticated user, role guards, pagination."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, Callable

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, PermissionDeniedError, RateLimitError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Authentication credentials were not provided")
    try:
        payload = decode_token(credentials.credentials)
    except JWTError:
        raise AuthenticationError("Invalid or expired token")
    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")
    user = db.get(User, uuid.UUID(user_id))
    if not user:
        raise AuthenticationError("User no longer exists")
    if not user.is_active:
        raise AuthenticationError("This account has been deactivated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole | str) -> Callable[[User], User]:
    allowed = {UserRole(r) for r in roles}

    def dependency(user: CurrentUser) -> User:
        if UserRole(user.role) not in allowed:
            raise PermissionDeniedError(
                "Your role does not have permission to perform this action"
            )
        return user

    return dependency


class Pagination:
    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number, 1-indexed"),
        page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    ):
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


PaginationDep = Annotated[Pagination, Depends(Pagination)]


def client_ip(request: Request) -> str | None:
    if not request.client:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host


@dataclass(slots=True)
class RequestInfo:
    """Request metadata used for audit trails and rate limiting."""

    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None


def get_request_info(request: Request) -> RequestInfo:
    return RequestInfo(
        ip=client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:400] or None,
        request_id=getattr(request.state, "request_id", None),
    )


RequestInfoDep = Annotated[RequestInfo, Depends(get_request_info)]


def enforce_rate_limit(scope: str, identity: str, *, limit: int | None = None, window: int | None = None):
    """Raise RateLimitError (429 + Retry-After) when the bucket is exhausted."""
    from app.core.rate_limit import check_rate_limit

    result = check_rate_limit(scope, identity, limit=limit, window=window)
    if not result.allowed:
        raise RateLimitError(
            f"Too many attempts. Try again in {result.retry_after} seconds.",
            retry_after=result.retry_after,
            details={"scope": scope, "limit": result.limit},
        )
    return result
