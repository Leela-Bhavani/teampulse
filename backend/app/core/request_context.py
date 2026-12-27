"""HTTP middleware: request correlation ids, structured access logs, security headers, Sentry."""
from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import settings
from app.core.logging import get_logger, path_ctx, request_id_ctx, user_id_ctx

logger = get_logger("http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token_r = request_id_ctx.set(request_id)
        token_p = path_ctx.set(f"{request.method} {request.url.path}")
        token_u = user_id_ctx.set(None)
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response: Response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.exception(
                "request failed",
                extra={"method": request.method, "path": request.url.path, "duration_ms": duration_ms},
            )
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            path_ctx.reset(token_p)
            user_id_ctx.reset(token_u)
            request_id_ctx.reset(token_r)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration_ms}ms"
        if request.url.path.startswith(settings.API_V1_PREFIX):
            log = logger.info if response.status_code < 500 else logger.error
            log(
                "request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "client_ip": request.client.host if request.client else None,
                    "user_agent": request.headers.get("user-agent", "")[:120],
                },
            )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Conservative hardening headers for API responses (nginx adds the rest for the SPA)."""

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response


def init_error_monitoring() -> None:
    """Initialise Sentry when configured. No-op without a DSN, so tests/local run unaffected."""
    if not settings.SENTRY_DSN:
        logger.info("error monitoring disabled (SENTRY_DSN not set)")
        return
    try:
        import sentry_sdk  # type: ignore
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    except ImportError:  # pragma: no cover - optional dependency
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed; error monitoring disabled")
        return
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=f"teampulse-api@{settings.APP_VERSION}",
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
    )
    logger.info("error monitoring enabled", extra={"provider": "sentry"})


def install_middlewares(app: FastAPI) -> None:
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
