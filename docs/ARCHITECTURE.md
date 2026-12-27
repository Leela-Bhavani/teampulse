# TeamPulse — Architecture (v1.1)

This document describes the system as it is implemented, including the v1.1 additions
(GitHub integration, sprints, workload intelligence, hardened auth, operational tooling).
It is deliberately concrete: every statement maps to a module in the repository.

---

## 1. Runtime topology

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Browser (React 18 + Vite + TypeScript)                                       │
│  • pages / components / hooks          • services/api.ts (single HTTP client) │
│  • access token in localStorage        • refresh token rotated transparently  │
└───────────────┬───────────────────────────────────────────┬──────────────────┘
                │ HTTPS (JSON, /api/**)                     │ WSS (/ws)
┌───────────────▼───────────────────────────────────────────▼──────────────────┐
│ FastAPI application (app/main.py)                                            │
│  middleware: request-id → structured logging → security headers → CORS →     │
│              rate-limit guard (per-route dependencies also enforce limits)   │
│  routers: auth · users · projects · teams · tasks · dependencies · blockers  │
│           activity · analytics · notifications · sprints · workload ·        │
│           github · webhooks · ws                                             │
│  services: pure-ish business logic, each owning its invariants               │
│  models: SQLAlchemy 2.0 ORM (21 tables) · schemas: Pydantic v2               │
└───────────────┬───────────────────────────────────────────┬──────────────────┘
                │ SQLAlchemy (psycopg 3, pooling)           │ in-process hub
┌───────────────▼──────────────────┐          ┌─────────────▼───────────────────┐
│ PostgreSQL 16                    │          │ ConnectionManager (WebSocket)   │
│  users, projects, teams, tasks,  │          │  per-user fan-out of events     │
│  dependencies, blockers,         │          │  + notification counters        │
│  milestones, comments, activity, │          └─────────────────────────────────┘
│  notifications, sprints,         │
│  user_time_off, github_*,        │          ┌─────────────────────────────────┐
│  refresh_tokens, security_events │◄─────────┤ GitHub (official REST API v3)   │
└──────────────────────────────────┘  httpx   │  live client  (GITHUB_API_MODE) │
                                              │  mock client  (default, no net) │
                                              └─────────────────────────────────┘
```

Two deployment shapes are supported and both are documented:

* **Development** — Vite dev server (5173) proxying `/api` and `/ws` to uvicorn (8000).
* **Production** — nginx serving the built SPA and proxying `/api` + `/ws` to
  gunicorn + `UvicornWorker` (see `docker-compose.prod.yml`, `frontend/nginx.prod.conf`).

---

## 2. Backend layering rules

| Layer | Path | Responsibility | May not |
|---|---|---|---|
| API | `app/api/v1/*.py` | HTTP contract, status codes, dependency wiring, response models | contain business rules |
| Schema | `app/schemas/*.py` | request/response validation, serialisation shapes | touch the ORM session |
| Service | `app/services/*.py` | business rules, transactions, activity/notification emission | depend on FastAPI request objects (except the `RequestInfo` dataclass) |
| Access | `app/core/permissions.py`, `app/access.py` | single source of truth for authorisation | be bypassed by any router |
| Model | `app/models/*.py` | persistence, constraints, relationships | perform I/O |
| Core | `app/core/*` | config, security primitives, logging, rate limiting, crypto, request context | know about features |

Every mutation follows the same shape:

```
router → service (validate + mutate + activity log + notification + realtime event) → commit
```

Activity rows and security events are **always** written server-side. The browser never
fabricates audit data.

---

## 3. Module map (v1.1 additions highlighted)

```
app/
├── core/
│   ├── config.py            settings (pydantic-settings), GITHUB_*, RATE_LIMIT_*, LOG_*
│   ├── security.py          bcrypt hashing, JWT access/refresh encode/decode
│   ├── crypto.py            ★ Fernet (HKDF from SECRET_KEY) for GitHub PATs
│   ├── rate_limit.py        ★ in-process sliding-window limiter + 429/Retry-After
│   ├── request_context.py   ★ contextvars request id / user id for logs
│   ├── logging.py           ★ JsonFormatter + configure_logging()
│   ├── exceptions.py        AppError hierarchy → {"error": {code, message, details}}
│   ├── permissions.py       role helpers
│   └── enums.py             shared enums (roles, statuses, severities…)
├── models/
│   ├── sprint.py            ★ Sprint + tasks.sprint_id / sprint_position
│   ├── github.py            ★ GitHubConnection / GitHubRepository / GitHubLink
│   ├── security.py          ★ RefreshToken / SecurityEvent
│   └── availability.py      ★ UserTimeOff + users.capacity_hours_per_week
├── services/
│   ├── token_service.py     ★ rotation, reuse detection, session listing, revocation
│   ├── security_audit.py    ★ security event writer (IP, UA, request id, severity)
│   ├── github/
│   │   ├── client.py        ★ GitHubClient protocol, LiveGitHubClient, MockGitHubClient
│   │   └── __init__.py      ★ client_for(db, actor) + reference extraction
│   ├── github_service.py    ★ connect/status/repos/link/sync/webhook/task detail
│   ├── sprint_service.py    ★ CRUD, activation, completion, burndown, velocity
│   ├── workload_service.py  ★ capacity, availability, explainable recommendations, apply
│   ├── ws_manager.py        connection manager, per-user fan-out
│   └── (existing) task_service · project_service · progress_service ·
│       analytics_service · health_service · notification_service · activity_service
└── api/v1/
    ├── sprints.py  workload.py  github.py  activity.py (security log)  ★
    ├── auth.py     (rewritten: refresh rotation, sessions, audit)      ★
    └── ws.py       (hardened: expiry grace window, refresh action)     ★
```

---

## 4. Data model (21 tables)

```
users ──< team_members >── teams ──< tasks >── task_comments
  │           │                        │            │
  │           └──< projects >──────────┘            └──< task_dependencies
  │                  │  │                                 (task ↔ task, cycle-checked)
  │                  │  ├──< milestones
  │                  │  ├──< blockers >──< blocker_comments
  │                  │  ├──< activities
  │                  │  ├──< sprints >──< tasks (sprint_id)
  │                  │  └──< github_repositories >──< github_links >── tasks
  │                  └── notifications (user-scoped)
  ├──< refresh_tokens    (hashed, family + rotation metadata)
  ├──< security_events   (audit trail, admin-readable)
  ├──< user_time_off     (availability windows for capacity math)
  └──< github_connections (encrypted PAT, one per user)
```

Key constraints worth knowing:

* `tasks.sprint_id` is nullable; a task belongs to at most one sprint.
* `github_repositories.project_id` is nullable — an unlinked repository keeps its cache.
* `refresh_tokens.token_hash` is a SHA-256 of the raw token; the raw value never lands in the DB.
* `security_events` is append-only (no update/delete endpoints exist).

---

## 5. Request lifecycle (mutation example)

```
PATCH /api/tasks/{id}/status
 └─ Depends(current_user)              JWT verified, user loaded, org resolved
 └─ Depends(rate_limit(...))           only on sensitive routes
 └─ service.update_status(...)
      ├─ Permissions(db, user).assert_can_edit_task(task)     403 on failure
      ├─ business validation (transition rules, dependency rule)  422/409
      ├─ ORM mutation + progress recalculation (progress_service)
      ├─ activity row ("Sara Khan moved X to In Progress")
      ├─ notification for the affected stakeholders
      └─ ConnectionManager.broadcast(user_ids, {"type": "task:updated", ...})
 └─ commit → response model → X-Request-ID / X-Response-Time headers
```

Errors never leak stack traces: `AppError` subclasses map to
`{"error": {"code", "message", "details"}}` with 400/401/403/404/409/422/429/503.

---

## 6. Security architecture (v1.1)

### 6.1 Token model

| Token | Lifetime | Storage | Rotation |
|---|---|---|---|
| Access (JWT HS256) | `ACCESS_TOKEN_EXPIRE_MINUTES` (30) | `localStorage` | reissued on refresh |
| Refresh (opaque, 43 chars) | `REFRESH_TOKEN_EXPIRE_DAYS` (14) | `localStorage`, SHA-256 in DB | **every refresh** |

* Reuse of a rotated refresh token is treated as theft: the entire **family** is revoked,
  a `REFRESH_REUSE_DETECTED` (CRITICAL) security event is written, and the client is forced
  to log in again.
* `GET /api/auth/sessions` lists live sessions with IP/user-agent/age; single and bulk
  revocation are supported (`DELETE /api/auth/sessions[/{id}]`).
* The frontend performs a single-flight refresh (concurrent 401s share one rotation) and
  retries the failed request once.

### 6.2 Rate limiting

`app/core/rate_limit.py` implements a sliding window per (route bucket, client identity) —
IP for anonymous traffic, user id when authenticated. Sensitive buckets:

```
POST /api/auth/login            10 / 5 min
POST /api/auth/register          5 / 15 min
POST /api/auth/refresh          30 / 5 min
POST /api/auth/change-password   5 / 10 min
```

Responses carry `Retry-After` and `429 rate_limited`; hits are audited.

### 6.3 WebSocket authentication

The token is validated **before** `accept()`; on expiry the server sends
`{"type":"token_expired"}`, allows a short grace window and accepts an in-band
`{"action":"refresh","token":"…"}`; otherwise it closes with 4401 (unauthorised) or
4403 (forbidden). Authorisation is re-checked per broadcast (users only receive events
for entities they can view).

### 6.4 GitHub credential handling

* PATs are encrypted with Fernet; the key is derived from `SECRET_ENC_KEY` (or `SECRET_KEY` when unset) via HKDF-SHA256.
* No endpoint returns the token — only `github_login`, `scopes`, timestamps, rate-limit state.
* Webhooks require `X-Hub-Signature-256` (HMAC-SHA256 over the raw body); unsigned payloads
  are rejected with 401 and audited against the tenant that owns the repository.
* `GITHUB_API_MODE=mock` is the default: a deterministic client is used, no network egress,
  no external account is ever touched by the test suite or the demo.

### 6.5 Authorisation matrix (enforced server-side)

| Capability | ADMIN | PROJECT_MANAGER | TEAM_LEADER | DEVELOPER |
|---|---|---|---|---|
| Create/delete project | ✓ | ✓ | – | – |
| Plan tasks, sprints, milestones | ✓ | ✓ | ✓ (own teams) | – |
| Move/update own task | ✓ | ✓ | ✓ | ✓ |
| Sprint activate/complete | ✓ | ✓ | ✓ | – |
| Apply workload recommendation | ✓ | ✓ | ✓ | – |
| Connect own GitHub account | ✓ | ✓ | ✓ | ✓ |
| Link repository to project | ✓ | ✓ (managed projects) | – | – |
| Read project repository activity | ✓ | ✓ | ✓ (member) | ✓ (member) |
| Read security audit log | ✓ | – | – | – |
| Manage users | ✓ | – | – | – |

---

## 7. Sprints

* One **ACTIVE** sprint per project (enforced by a partial unique index plus a service check).
* `POST /api/sprints/{id}/activate` snapshots `committed_points` from the tasks currently in
  the sprint, so later scope changes cannot retroactively "improve" velocity.
* `POST /api/sprints/{id}/complete` records completion; unfinished tasks return to the backlog
  — **nothing is auto-completed**.
* Burndown derives remaining scope per day from task `completed_at` against the linear ideal;
  `on_track` compares the actual burn against the ideal at the evaluation date.

## 8. Workload intelligence

```
weighted_load = remaining_hours × priority_factor × urgency_factor
utilisation   = weighted_load / effective_capacity × 100
effective_capacity = capacity_hours_per_week × working_days/5 − time_off_hours
```

`priority_factor` (CRITICAL 1.6 / HIGH 1.3 / MEDIUM 1.0 / LOW 0.7) and `urgency_factor`
(1.3 overdue, 1.15 due within 7 days, else 1.0) are returned with every response so the
UI can explain the number instead of asserting it.

The recommender is a deterministic greedy search: for each overloaded person it evaluates
each open task × each eligible teammate (same team or project member, not the same person,
not blocked), computes the projected utilisation on both sides, and keeps the move that
reduces the overload without pushing the receiver above the target. Every recommendation
carries ≥3 human-readable `reasons`, projected utilisation before/after, blockers and
`confidence`. **Nothing is applied automatically** — `POST /api/workload/apply` requires a
planner, re-validates the state, writes an activity row, notifies both people and broadcasts
a realtime event.

## 9. Observability

* One JSON log line per request: `timestamp, level, logger, message, request_id, user_id,
  method, path, status, duration_ms, service, environment, version`.
* `X-Request-ID` is echoed (or generated) and reused in audit rows; `X-Response-Time` in ms.
* `/api/health` — liveness only (preserved v1.0 shape).
* `/api/ready` — DB round-trip, Alembic head comparison, WebSocket manager, mock/live GitHub
  mode; returns 503 with the failing component so an orchestrator stops routing traffic.
* Optional Sentry (`SENTRY_DSN`); without a DSN the hook is a no-op that logs once.

## 10. Frontend architecture

```
services/api.ts        fetch wrapper: base URL, auth header, error envelope → ApiError,
                       refresh-token rotation + single retry on 401, AbortSignal support
services/index.ts      one typed object per resource (auth, sprints, workload, github, …)
hooks/useQuery.ts      loading/error/abort state; refetches when `skip` flips
context/               Auth (token pair), Realtime (WS + event bus), Notifications, Theme, Toast
pages/                 Dashboard, Projects(+detail tabs incl. Code activity), Sprints,
                       Workload, GitHub, Security (admin), Tasks, Analytics, Health, …
components/            ui primitives, charts (recharts), tasks, github/ProjectCodePanel
```

Realtime events (`task:updated`, `sprint:activated`, `github:synced`, `notification:new`, …)
invalidate the affected queries via `useRealtimeRefresh`, so the UI stays consistent without
polling. Heavy pages are code-split; vendor chunks (react, recharts, icons) are separated.

## 11. Testing strategy

| Layer | Tool | Count | Focus |
|---|---|---|---|
| Backend unit + integration | pytest (+ httpx TestClient, SQLite-compatible schema on test DB) | **136** | auth/rotation/rate limits, sprints, workload math, GitHub linking/webhooks, observability, existing CRUD/permissions |
| Frontend unit | Vitest + React Testing Library | **25** | API client/refresh, auth, dashboard KPIs, task board/panel, sprints, workload approvals, view switching |
| Live E2E | Playwright scripts (`/tmp` smoke + `frontend/scripts/screenshots.mjs`) | 25 checks + 18 screenshots | real API, real Postgres, console-error free |

CI order: `pytest` → `vitest` → `tsc --noEmit` → `vite build` → optional live smoke.
