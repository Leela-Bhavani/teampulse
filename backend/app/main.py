"""TeamPulse API entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import (
    activity,
    analytics,
    auth,
    blockers,
    dependencies,
    github,
    notifications,
    projects,
    sprints,
    tasks,
    teams,
    users,
    workload,
    ws,
)
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import setup_logging
from app.core.request_context import init_error_monitoring, install_middlewares
from app.db.session import engine
from app.websocket.broker import broker

setup_logging()
init_error_monitoring()
logger = logging.getLogger("teampulse")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await broker.start()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("database connection verified")
    except Exception:  # noqa: BLE001
        logger.warning("database is not reachable at startup; requests will fail until it is", exc_info=True)
    logger.info("%s started (env=%s)", settings.PROJECT_NAME, settings.ENVIRONMENT)
    yield
    await broker.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.APP_VERSION,
    description=(
        "TeamPulse - Intelligent Team & Project Progress Tracking System.\n\n"
        "Role-based project, team and task tracking with automatic progress calculation, "
        "dependency cycle detection, rule-based health scoring, blocker management, "
        "notifications and WebSocket real-time updates.\n\n"
        "v1.1 adds GitHub integration (commits/PRs linked to tasks), agile sprints with burndown, "
        "an explainable workload planner, refresh-token rotation with revocation and structured "
        "audit logging."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"https://.*\.e2b\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Uniform error envelope: {"error": {"code": ..., "message": ..., "details": ...}}
# ---------------------------------------------------------------------------
@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        headers=getattr(exc, "headers", None) or None,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed",
                "details": [
                    {"field": ".".join(str(p) for p in err["loc"][1:]), "message": err["msg"]}
                    for err in exc.errors()
                ],
            }
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail), "details": None}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "An unexpected error occurred", "details": None}},
    )


install_middlewares(app)

for module in (
    auth,
    users,
    projects,
    teams,
    tasks,
    dependencies,
    blockers,
    notifications,
    analytics,
    activity,
    github,
    sprints,
    workload,
):
    app.include_router(module.router, prefix=settings.API_V1_PREFIX)
# GitHub adds project-scoped routes (/projects/{id}/repositories, /github/activity, /github/sync)
app.include_router(github.project_router, prefix=settings.API_V1_PREFIX)
app.include_router(github.webhook_router, prefix=settings.API_V1_PREFIX)
app.include_router(ws.router)


@app.get("/api/ready", tags=["System"])
def readiness():
    """Readiness probe: verifies the database, migration head and realtime subsystem."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    checks: dict[str, object] = {}
    ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001
        checks["database"] = "unavailable"
        ok = False
    try:
        db_heads = set()
        with engine.connect() as conn:
            row = conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            db_heads = {r[0] for r in row}
        script = ScriptDirectory.from_config(Config("alembic.ini"))
        expected = set(script.get_heads())
        checks["migrations"] = "up_to_date" if db_heads == expected else f"pending: {sorted(expected - db_heads)}"
        ok = ok and db_heads == expected
    except Exception:  # noqa: BLE001
        checks["migrations"] = "unknown"
    try:
        from app.websocket.manager import manager

        checks["websocket_manager"] = "ok"
        checks["websocket_connections"] = manager.online_count()
    except Exception:  # noqa: BLE001
        checks["websocket_manager"] = "unavailable"
        ok = False
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "not_ready", "checks": checks, "version": app.version},
    )


@app.get("/api/health", tags=["System"])
def health():
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    from app.websocket.manager import manager

    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "websocket_connections": manager.online_count(),
        "version": app.version,
        "environment": settings.ENVIRONMENT,
    }
