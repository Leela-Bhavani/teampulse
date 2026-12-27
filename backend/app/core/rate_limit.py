"""Fixed-window rate limiting for authentication endpoints.

Design notes
------------
* In-process token counter with a monotonic clock: no extra infrastructure required for a
  single-instance deployment, which is the documented default.
* The store is an interface (``RateLimitStore``); swapping in Redis for a multi-replica deployment
  only requires implementing three methods - see docs/ARCHITECTURE.md.
* Buckets are swept lazily so memory cannot grow without bound (``RATE_LIMIT_MAX_BUCKETS``).
* The limiter fails **open** on internal errors: blocking all logins because a counter broke is
  worse than allowing one extra attempt, and the attempt is still audit-logged.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("rate_limit")


@dataclass
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int
    limit: int


class InMemoryRateLimitStore:
    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: int) -> RateLimitResult:
        now = time.monotonic()
        with self._lock:
            if len(self._buckets) > settings.RATE_LIMIT_MAX_BUCKETS:
                self._buckets.clear()
            reset_at, count = self._buckets.get(key, (now + window, 0))
            if now >= reset_at:
                reset_at, count = now + window, 0
            count += 1
            self._buckets[key] = (reset_at, count)
            retry_after = max(0, int(reset_at - now) + 1)
        return RateLimitResult(
            allowed=count <= limit,
            remaining=max(0, limit - count),
            retry_after=retry_after,
            limit=limit,
        )

    def reset(self, prefix: str | None = None) -> None:
        with self._lock:
            if prefix is None:
                self._buckets.clear()
            else:
                for key in [k for k in self._buckets if k.startswith(prefix)]:
                    self._buckets.pop(key, None)


store: InMemoryRateLimitStore = InMemoryRateLimitStore()


def check_rate_limit(scope: str, identity: str, *, limit: int | None = None, window: int | None = None) -> RateLimitResult:
    """Count one attempt for ``scope:identity`` and report whether it is allowed."""
    if not settings.RATE_LIMIT_ENABLED:
        window = window or settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
        return RateLimitResult(True, limit or settings.AUTH_RATE_LIMIT_ATTEMPTS, window, limit or 0)
    limit = limit or settings.AUTH_RATE_LIMIT_ATTEMPTS
    window = window or settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
    try:
        return store.hit(f"{scope}:{identity}", limit, window)
    except Exception:  # pragma: no cover - defensive: never fail closed
        logger.exception("rate limiter failure, allowing request", scope=scope)
        return RateLimitResult(True, limit, window, limit)


def reset_rate_limits(prefix: str | None = None) -> None:
    """Used by tests and by the admin 'unlock account' action."""
    store.reset(prefix)
