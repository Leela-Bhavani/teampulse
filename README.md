# TeamPulse — Intelligent Team & Project Progress Tracking System

A production-shaped, full-stack delivery intelligence platform for engineering organizations:
projects, teams, tasks, dependencies, blockers, real-time updates, automatic progress
calculation, rule-based project health scoring and workload analytics.

**Built by Nalla Leela Bhavani** — full-stack portfolio project (design, API, database, tests, docs).

> **Status: v1.1 complete and verified.** The backend runs against PostgreSQL, the frontend runs
> against the live API, **136 backend tests** and **25 frontend tests** pass, a live end-to-end
> script validated **25/25** acceptance flows (auth, RBAC, Kanban persistence, weighted progress,
> dependency cycles, blockers, health scoring, notifications, WebSockets) and a second smoke run
> validated the v1.1 additions (token rotation + reuse detection, sprints/burndown/velocity,
> capacity & recommendations, GitHub linking, admin audit log, `/api/ready`).
>
> **v1.1 adds:** GitHub integration (commits/PRs linked to tasks), agile sprints with burndown &
> velocity, explainable workload rebalancing (human-approved only), refresh-token rotation with
> reuse detection, auth rate limiting, an admin security audit log, production deployment configs,
> structured logging, health/readiness probes and a tested backup/restore runbook.
> Everything v1.0 did still works — the new API surface is additive.

---

## 1. Project overview

Organizations typically run several teams working on different modules of the same product.
Managers need to know **how much is actually done**, **which teams are working**, **what is
blocked**, **who owns what**, **which teams are slipping**, and **whether the deadline is
realistic** — usually scattered across spreadsheets, chat and issue trackers.

TeamPulse centralises that: a single dashboard where progress is *computed*, not typed, where
every risk classification comes with the reasons behind it, and where changes propagate live to
everyone who is allowed to see them.

### What makes it more than CRUD

| Capability | Implementation |
| --- | --- |
| Progress | Weighted server-side computation from task state (never stored by hand) |
| Dependencies | Graph with DFS cycle detection, delayed-prerequisite detection, schedule-risk flags |
| Health | Deterministic rule engine with configurable thresholds, explicit reasons + recommendations |
| Real-time | Authenticated WebSockets, server-resolved recipients, durable notifications |
| Authorization | Resource-level checks in the service layer (not just hidden buttons) |
| Audit | Server-generated activity log with actor, entity, old/new values |
| Analytics | Live aggregation queries per role scope (org / portfolio / team / personal) |

---

## 2. Feature list

**Authentication & users**
- Registration (first user of a workspace becomes `ADMIN`), login, logout, password change
- Argon2 password hashing, JWT access tokens, protected routes, inactive-account rejection
- Profile management, administrator user management (create / role change / deactivate)

**Projects**
- CRUD with validation (key uniqueness, date ordering), search, filter by status/priority, sorting, pagination
- Automatic weighted completion %, days remaining, overdue task count, open blockers, health status
- Milestones with status + completion timestamps
- Delete guarded: completed projects must be archived (status → Cancelled) instead of deleted

**Teams**
- Create/edit teams inside a project, assign a leader, add/remove members (leader always retained)
- Team progress from its own tasks, per-member workload, open blockers per team

**Tasks**
- Full field set (priority, status, dates, estimate, actual effort, progress, weight)
- Kanban board with HTML5 drag & drop — **status and ordering persist in PostgreSQL**
- Table view with search, status/priority/assignee filters, "overdue only", sorting, pagination
- Comments, dependency graph (prerequisites + dependents), linked blockers
- Status transition table rejects illegal jumps; completing a task forces progress to 100%

**Dependencies**
- Create/remove prerequisite edges within a project; duplicate and self edges rejected
- **Cycle prevention** via iterative DFS reachability before insert
- Prerequisites that are overdue are flagged as delayed; dependent tasks surface schedule risk

**Blockers**
- Report with severity + optional task link, status workflow (Open → Investigating → Resolved / Won't fix)
- Comments, resolution audit (who/when), notifications to team leadership and the project manager
- Unresolved blockers appear on dashboards and reduce the health score

**Notifications & real-time**
- Nine notification types, unread counter, mark-one / mark-all read, paginated history
- WebSocket channel `/ws?token=…` with JWT validation on connect
- Events: `task:created`, `task:updated`, `task:moved`, `task:comment`, `task:dependency`,
  `blocker:created`, `blocker:updated`, `blocker:comment`, `team:*`, `project:updated`,
  `milestone:*`, `notification`, `notifications:refresh`

**Analytics & health**
- Role-scoped dashboards (admin / manager / team leader / developer) with Recharts
- Completion trend, status mix, priority mix, team & member progress, upcoming deadlines
- Workload monitoring with configurable overload thresholds and CSV export
- Project health page grouping projects by Delayed / At Risk / On Track with reasons and recommendations

**GitHub integration (v1.1)**
- Connect a GitHub account with a fine-grained PAT — encrypted at rest (Fernet + HKDF), never returned by any endpoint
- Repositories linked to projects one-to-one (`/api/projects/{id}/repositories`)
- Commits and pull requests linked to tasks via the `TP-<task-ref>` convention, or manually
- PR state, review state, merge state and CI state snapshotted per link, so task pages show
  "merged · approved · CI success" without a live API call
- Repository activity panel per project (recent commits, PRs, contributors, stale-snapshot warning)
- Sync endpoint (`POST /api/projects/{id}/github/sync`) plus signed webhooks (`push`, `pull_request`)
- Rate-limit aware: snapshots persist `X-RateLimit-*`, return `429 github_rate_limited` with
  `Retry-After`, and cached activity keeps rendering during an outage
- `GITHUB_API_MODE=mock` (default) uses a deterministic client — the demo and the test suite
  never contact an external account; `live` uses the official REST API v3 over httpx with ETags

**Agile sprints (v1.1)**
- Sprint CRUD with validation, one **ACTIVE** sprint per project (index + service check)
- Backlog of unscheduled tasks; add/remove tasks from a sprint in one call
- Sprint progress: committed vs completed points, blocked tasks, days remaining, % complete
- Burndown derived from task `completed_at` vs a linear ideal line, with an `on_track` verdict
- Activation snapshots committed points; completion returns unfinished tasks to the backlog
  (nothing is ever auto-completed), and velocity is computed across closed sprints only

**Smart workload distribution (v1.1)**
- Capacity model: weekly hours per person + declared time-off windows (availability)
- Load = remaining hours × priority factor × due-date urgency, compared to *effective* capacity
- Deterministic, explainable recommendations: projected utilisation before/after, ≥3 reasons,
  blockers and confidence — computed per project or org-wide
- **Never automatic**: a planner must approve each move (`POST /api/workload/apply`), which is
  audited, notified and broadcast in real time

**Security & audit (v1.1)**
- Refresh-token rotation (SHA-256 stored) with family revocation on reuse detection
- Per-device sessions with individual and bulk revocation
- Rate limiting on login/register/refresh/change-password (429 + `Retry-After`, audited)
- Hardened WebSocket auth (validate before accept, in-band re-auth after expiry, 4401/4403)
- Admin-only security audit log (`/api/activity/security`) with filtering by type, severity and free text
- Every authorization rule re-reviewed and asserted by tests

**Deployment & observability (v1.1)**
- Production compose stack (`docker-compose.prod.yml`): db → one-shot `migrate` → gunicorn+uvicorn backend → nginx SPA
- Structured JSON logs with request id, user id, latency and status; `X-Request-ID` / `X-Response-Time`
- `/api/health` (liveness) and `/api/ready` (DB + migration head + realtime + GitHub mode)
- Optional Sentry error monitoring (no-op without a DSN)
- `scripts/backup.sh` / `scripts/restore.sh` with checksum verification; restore drill documented

**Audit**
- Activity feed per project and organization-wide (server-generated only)

---

## 3. Technology stack

**Frontend** React 18 · Vite 5 · TypeScript 5 · Tailwind CSS 3 · React Router 6 · Recharts 2 · lucide-react
**Backend** Python 3.12+ · FastAPI 0.115 · SQLAlchemy 2.0 · Pydantic 2 · Alembic 1.14 · Uvicorn
**Backend (v1.1)** gunicorn 23 (UvicornWorker) · httpx 0.28 (GitHub REST) · cryptography (Fernet) · python-json-logger-free custom `JsonFormatter`
**Database** PostgreSQL 16/17 (psycopg 3)
**Realtime** FastAPI WebSockets
**Auth** JWT (python-jose) + Argon2 (argon2-cffi)
**Testing** Pytest + FastAPI TestClient (backend) · Vitest + React Testing Library (frontend)
**Tooling** Docker & Docker Compose · Makefile · Git

---

## 4. System architecture

```
┌───────────────────────────────────────────────────────────────────────┐
│  React SPA (Vite + TS + Tailwind)                                     │
│  pages → hooks/useQuery → services/* (typed fetch client)             │
│  contexts: Auth · Theme · Toast · Realtime · Notifications            │
└──────────┬───────────────────────────────────────┬────────────────────┘
           │ REST /api (JSON, JWT bearer)          │ WebSocket /ws?token=
┌──────────▼───────────────────────────────────────▼────────────────────┐
│  FastAPI application                                                  │
│  api/v1 routers (thin) → services (business rules) → repositories     │
│                       ↘ schemas (validation/serialisation)            │
│  core: config · security · exceptions · permissions                   │
│  websocket: ConnectionManager (per-user sockets) + EventBroker        │
│              (sync→async bridge, marshals onto the app event loop)    │
└──────────┬────────────────────────────────────────────────────────────┘
           │ SQLAlchemy 2.0 ORM (transactional unit of work per request)
┌──────────▼────────────────────────────────────────────────────────────┐
│  PostgreSQL: organizations · users · projects · project_members ·     │
│  teams · team_members · tasks · task_dependencies · task_comments ·   │
│  blockers · blocker_comments · notifications · project_milestones ·   │
│  activity_logs                                                        │
└───────────────────────────────────────────────────────────────────────┘
```

Deeper detail (module map, request lifecycle, security architecture, permission matrix):
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Layering rules**
- **Routes** parse/validate input, call one service, commit, and return a schema. No business logic.
- **Services** own the rules, call `Permissions` for authorization, write audit log entries and
  publish realtime events. They never build HTTP responses.
- **Repositories** contain reusable queries only (no rules).
- **Schemas** define the API contract; **models** define persistence.

```
teampulse/
├── backend/
│   ├── app/
│   │   ├── api/            # deps.py + v1 routers (auth, users, projects, teams, tasks,
│   │   │                   # dependencies, blockers, notifications, analytics, activity,
│   │   │                   # sprints, workload, github, webhooks, ws)
│   │   ├── core/           # config, security (JWT/Argon2), exceptions, permissions matrix
│   │   ├── db/             # declarative base (naming conventions), engine/session
│   │   ├── models/         # 21 SQLAlchemy models (incl. sprints, github_*, refresh_tokens,
│   │   │                   #   security_events, user_time_off)
│   │   ├── schemas/        # Pydantic request/response models
│   │   ├── repositories/   # query layer
│   │   ├── services/       # access, auth, user, project, team, task, dependency, blocker,
│   │   │                   # progress, health, analytics, notification, activity, serializers,
│   │   │                   # token_service, security_audit, github_service, github/client,
│   │   │                   # sprint_service, workload_service
│   │   ├── websocket/      # manager + broker
│   │   ├── seed/           # demo data seeder
│   │   └── main.py         # app factory, exception envelope, CORS, lifespan
│   ├── alembic/            # migrations (initial schema → v1.1 head)
│   ├── gunicorn.conf.py · Dockerfile.prod · requirements-prod.txt
│   └── tests/              # 136 tests
├── frontend/
│   └── src/
│       ├── components/     # ui/ layout/ charts/ tasks/ projects/ blockers/ common.tsx
│       ├── context/        # Auth, Theme, Toast, Realtime, Notifications
│       ├── hooks/          # useQuery
│       ├── pages/          # Sprints, Workload, GitHub, Security + the v1.0 pages
│       ├── services/       # api client + typed endpoint modules
│       ├── types/ utils/ test/
├── docs/                   # ARCHITECTURE · API · MIGRATIONS · OPERATIONS · DECISIONS · screenshots
├── scripts/                # dev_postgres.sh · backup.sh · restore.sh
├── docker-compose.yml · docker-compose.prod.yml · Makefile · README.md · .env.example
├── .env.production.example
```

---

## 5. Database schema overview

**21 tables**, UUID primary keys, `created_at`/`updated_at` on every entity, explicit indexes on
foreign keys and frequent filters, unique constraints preventing duplicates, CHECK constraints
for numeric ranges, and FK policies chosen per relationship (`CASCADE` for owned rows,
`SET NULL` for soft references such as task assignee, `RESTRICT` for project manager).

| Table | Key columns | Notable constraints |
| --- | --- | --- |
| `organizations` | name, slug | `slug` unique |
| `users` | organization_id→orgs, email, hashed_password, role, is_active | unique `(organization_id, email)` |
| `projects` | organization_id, key, name, manager_id→users, start_date, deadline, priority, status | unique `(organization_id, key)` |
| `project_members` | project_id, user_id | unique `(project_id, user_id)` |
| `teams` | project_id, name, leader_id→users | unique `(project_id, name)` |
| `team_members` | team_id, user_id | unique `(team_id, user_id)` |
| `tasks` | project_id, team_id, title, assignee_id, created_by_id, priority, status, start/due dates, estimated_hours, actual_hours, progress, weight, position | `progress BETWEEN 0 AND 100`, `weight > 0`, `due_date >= start_date`, composite indexes `(project_id,status)`, `(assignee_id,status)` |
| `task_dependencies` | task_id, depends_on_task_id | unique edge, `task_id <> depends_on_task_id` |
| `task_comments` | task_id, author_id, body | — |
| `blockers` | project_id, task_id, severity, status, reported_by_id, resolved_by_id, resolved_at | — |
| `blocker_comments` | blocker_id, author_id, body | — |
| `notifications` | user_id, type, title, message, link, project_id, is_read | indexed `(user_id, is_read)` |
| `project_milestones` | project_id, name, due_date, status, completed_at | unique `(project_id, name)` |
| `activity_logs` | organization_id, project_id, actor_id, action, entity_type, entity_id, summary, old_value, new_value | index `(project_id, created_at)` |

### v1.1 tables

| Table | Key columns | Notable constraints |
| --- | --- | --- |
| `sprints` | project_id, name, goal, status, start_date, end_date, capacity_hours, committed_points, completed_points, started_at, completed_at | index `(project_id, status)`; one ACTIVE sprint per project |
| `user_time_off` | user_id, start_date, end_date, hours_per_day, reason | index `(user_id, start_date, end_date)` |
| `github_connections` | user_id, github_login, encrypted_token, token_fingerprint, scopes, rate_limit_* | unique `user_id`; token encrypted (Fernet/HKDF) |
| `github_repositories` | organization_id, project_id, owner, name, full_name, default_branch, activity_cache, last_synced_at | unique `(organization_id, full_name)`; nullable project link |
| `github_links` | task_id, repository_id, link_type, external_id, number, state, review_state, checks_state, merged_at, source | unique `(task_id, link_type, external_id)` |
| `refresh_tokens` | user_id, token_hash, family_id, rotated_from, used_at, revoked_at, ip_address, user_agent | unique `token_hash`, index `(user_id, revoked_at)` |
| `security_events` | organization_id, actor_id, event_type, severity, summary, ip_address, request_id, metadata | append-only; index `(organization_id, created_at)`, `(event_type, created_at)` |
| `tasks` (changed) | + `sprint_id`, `sprint_position` | nullable FK → `sprints.id` |
| `users` (changed) | + `capacity_hours_per_week` | server default 40 |

Migrations are generated and applied with Alembic:

```
c15515d4c4ce  initial schema (v1.0, 15 tables)
e031c34bc765  github integration, sprints, workload, refresh tokens, security audit (v1.1 head)
```

Details, round-trip commands and house rules: [`docs/MIGRATIONS.md`](docs/MIGRATIONS.md).

---

## 6. API documentation

Interactive docs (Swagger UI) are generated by FastAPI:

- Swagger UI → <http://localhost:8000/docs>
- ReDoc → <http://localhost:8000/redoc>
- OpenAPI JSON → <http://localhost:8000/openapi.json>

All endpoints are prefixed with `/api`. Authenticated endpoints require `Authorization: Bearer <jwt>`.

| Method & path | Purpose | Who |
| --- | --- | --- |
| `POST /api/auth/register` | Create workspace + user (first user = ADMIN) | public |
| `POST /api/auth/login` | Obtain JWT | public |
| `GET /api/auth/me` | Current user | any |
| `POST /api/auth/change-password` | Rotate password | any |
| `GET/POST/PATCH/DELETE /api/users…` | User administration, profile, workload | ADMIN (list: ADMIN/PM/TL) |
| `GET/POST/PATCH/DELETE /api/projects…` | Projects, health, milestones, members | scoped |
| `GET/POST/PATCH/PUT/DELETE /api/teams…` | Teams, membership sync | scoped |
| `GET /api/tasks`, `GET /api/tasks/board` | Filtered task list / Kanban columns | scoped |
| `POST /api/tasks`, `PATCH /api/tasks/{id}` | Create / edit task | planner roles |
| `PATCH /api/tasks/{id}/status|progress|move` | Status, progress, Kanban drop | assignee or planner |
| `GET/POST /api/tasks/{id}/comments` | Task discussion | project readers |
| `GET /api/tasks/{id}/dependencies` | Prerequisites, dependents, blocked state | project readers |
| `POST /api/dependencies`, `DELETE /api/dependencies/{id}` | Add (cycle-checked) / remove edge | planner roles |
| `GET /api/dependencies/project/{id}/risks` | Delayed prerequisites | project readers |
| `GET/POST/PATCH/DELETE /api/blockers…` | Blocker lifecycle + comments | scoped |
| `GET /api/notifications`, `GET …/unread-count`, `POST …/read`, `POST …/read-all` | Notification centre | self |
| `GET /api/analytics/dashboard|workload|projects/health` | Aggregations | scoped |
| `GET /api/activity` | Audit feed | scoped |
| `WS /ws?token=<jwt>` | Realtime events | any authenticated socket |

### v1.1 endpoints (97 operations in total)

| Method & path | Purpose | Who |
| --- | --- | --- |
| `POST /api/auth/refresh` | Rotate the refresh token (reuse revokes the family) | any authenticated client |
| `POST /api/auth/logout` | Revoke the presented refresh token | self |
| `GET /api/auth/sessions`, `DELETE /api/auth/sessions[/{id}]` | List / revoke devices | self |
| `GET/POST/PATCH/DELETE /api/sprints…` | Sprint CRUD | planners |
| `POST /api/sprints/{id}/activate`, `POST /api/sprints/{id}/complete` | Sprint lifecycle | planners |
| `GET /api/sprints/{id}/burndown`, `GET /api/sprints/velocity/{id}`, `GET /api/sprints/backlog/{id}` | Analytics & backlog | project readers |
| `POST /api/sprints/{id}/tasks`, `DELETE /api/sprints/{id}/tasks/{task_id}` | Add / remove tasks | planners |
| `GET /api/workload/capacity`, `/recommendations` | Load & rebalancing advice | planners |
| `POST /api/workload/apply` | Approve a recommended move (audited) | ADMIN / PM / TL |
| `GET/POST/DELETE /api/workload/availability…` | Declared time off | self |
| `GET /api/github/status`, `POST /api/github/connect`, `DELETE /api/github/disconnect` | Account connection (token encrypted, never returned) | self |
| `GET /api/github/repositories` | Repositories visible to the token | connected users |
| `GET/POST/DELETE /api/projects/{id}/repositories…` | Link / unlink repositories | project manager, admin |
| `POST /api/projects/{id}/github/sync`, `GET /api/projects/{id}/github/activity` | Sync / repository activity | project readers |
| `GET /api/github/tasks/{task_id}`, `POST /api/github/links`, `DELETE /api/github/links/{id}` | Task links + suggestions | project readers / planners |
| `POST /api/webhooks/github` | Signed webhook (`push`, `pull_request`) | HMAC signature only |
| `GET /api/activity/security` | Security audit trail | **ADMIN only** |
| `GET /api/health`, `GET /api/ready` | Liveness / readiness (DB + migration head) | public |

Conventions: pagination via `page`/`page_size` (`{items,total,page,page_size}`), filtering via
query params, sorting via `sort_by`/`sort_dir`, and a uniform error envelope:

```json
{ "error": { "code": "dependency_cycle", "message": "Circular dependency detected …", "details": null } }
```

Status codes: `200/201` success, `401` unauthenticated, `403` forbidden, `404` missing,
`409` conflict (duplicates, invalid transition, cycle, delete guard, second active sprint),
`422` validation, `429` rate limited (honour `Retry-After`), `503` not ready.

Full reference with payload examples, the WebSocket protocol and security event types:
[`docs/API.md`](docs/API.md).

---

## 7. Installation

### Prerequisites
- Python 3.12+ (tested on 3.13)
- Node.js 20+
- PostgreSQL 16/17 — either local, or via the provided Docker Compose service

### 7.1 Clone and configure

```bash
git clone <your-repo-url> teampulse && cd teampulse

cp backend/.env.example backend/.env
cp .env.example .env            # used by docker compose (SECRET_KEY)
```

Edit `backend/.env` — at minimum `DATABASE_URL` and `SECRET_KEY`
(`openssl rand -hex 32`). Real `.env` files are git-ignored; only `.env.example` is committed.

### 7.2 Start PostgreSQL

**Option A — Docker (recommended)**

```bash
docker compose up -d db
# PostgreSQL 16 on localhost:5432 (user/password/db: teampulse)
```

**Option B — existing local PostgreSQL**

```bash
createdb teampulse && createdb teampulse_test
# DATABASE_URL=postgresql+psycopg://<user>:<pass>@localhost:5432/teampulse
```

**Option C — no Docker, no local server (sandboxed CI)**

```bash
./scripts/dev_postgres.sh     # extracts PostgreSQL 17 under /tmp and runs it on :5433
```
Then set `DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:5433/teampulse`.

### 7.3 Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head                    # create the schema
python -m app.seed.seed --force         # load demo data (idempotent guard, --force resets)
uvicorn app.main:app --reload --port 8000
```

- API: <http://localhost:8000/api/health>
- Swagger: <http://localhost:8000/docs>

### 7.4 Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Vite proxies `/api` and `/ws` to `http://127.0.0.1:8000`, so the browser only talks to one origin
(no CORS or localhost issues). Override with `VITE_PROXY_TARGET` / `VITE_PROXY_TARGET_WS`.

### 7.5 Everything with Docker Compose

```bash
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.seed.seed --force
# web → http://localhost:8080   api → http://localhost:8000/docs
```

### 7.6 Make shortcuts

```bash
make install   # backend venv + npm install
make db-up     # docker postgres
make migrate   # alembic upgrade head
make seed      # demo data
make backend   # uvicorn --reload
make frontend  # vite dev server
make test      # pytest + vitest
```

### 7.7 Production deployment

```bash
cp .env.production.example .env.production     # DATABASE_URL, SECRET_KEY, CORS_ORIGINS, GITHUB_*
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
curl -fsS http://localhost:8080/api/ready      # {"status":"ready", …}
```

The stack runs db → one-shot `alembic upgrade head` (`migrate` service) → gunicorn + UvicornWorker
backend (non-root, `max_requests` recycling, healthcheck) → nginx serving the built SPA with a
CSP, gzip, immutable asset caching and `/api` + `/ws` proxying.

### 7.8 Backup & restore

```bash
DATABASE_URL=postgresql+psycopg://… BACKUP_DIR=./backups ./scripts/backup.sh
# → backups/teampulse-<timestamp>.dump + .sha256 (retention via RETAIN_DAYS)

TARGET_DATABASE_URL=postgresql+psycopg://…/teampulse_restore_check \
  ./scripts/restore.sh backups/teampulse-<timestamp>.dump --clean
```

The drill was executed against the seeded database: 116 KB dump, checksum verified, restored into
a scratch database and verified row-for-row (`users=16 tasks=26 sprints=4 github_links=14
security_events=6`, `alembic_version = e031c34bc765`). Runbook, RPO/RTO targets and incident
playbooks: [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

### 7.9 Documentation index

| Document | Contents |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | runtime topology, layer rules, module map, data model, request lifecycle, security architecture, permission matrix, sprints & workload design, observability, testing strategy |
| [`docs/API.md`](docs/API.md) | every endpoint with payload examples, error envelope, rate limits, WebSocket protocol, security event types |
| [`docs/MIGRATIONS.md`](docs/MIGRATIONS.md) | migration chain, what v1.1 adds, apply/rollback, house rules |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | configuration, dev/prod deployment, health & readiness, rate limiting at scale, backup/recovery runbook, incident playbooks |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | engineering decisions and technical challenges (rotation, GitHub, sprints, workload model, observability, deliberate non-goals) |
| [`docs/ENHANCEMENT_PLAN.md`](docs/ENHANCEMENT_PLAN.md) | v1.1 delivery checklist, item by item, with verification notes |

---

## 8. Demo credentials

Seeded by `python -m app.seed.seed` for the demo organization **Northwind Commerce**
(e-commerce delivery programme). **These are demo-only credentials — never use them in production.**

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@teampulse.dev` | `Admin@12345` |
| Project Manager | `priya.nair@teampulse.dev` | `Password@123` |
| Project Manager | `arjun.mehta@teampulse.dev` | `Password@123` |
| Team Leader | `neha.shah@teampulse.dev` | `Password@123` |
| Team Leader | `rohit.verma@teampulse.dev` | `Password@123` |
| Team Leader | `kabir.singh@teampulse.dev` | `Password@123` |
| Developer | `sara.khan@teampulse.dev` | `Password@123` |
| Developer | `isha.gupta@teampulse.dev` | `Password@123` |
| Developer | `vikram.iyer@teampulse.dev` · `daniel.fernandes@teampulse.dev` | `Password@123` |
| Developer | `meera.pillai@teampulse.dev` · `aditya.rao@teampulse.dev` | `Password@123` |
| Developer | `lena.zhao@teampulse.dev` · `farhan.ali@teampulse.dev` | `Password@123` |
| Developer | `tanvi.desai@teampulse.dev` · `sameer.joshi@teampulse.dev` | `Password@123` |

The login screen has one-click fill buttons for four of these accounts.

Seed contents: 1 organization, 16 users across 4 roles, 4 projects (Aurora Commerce Platform,
One-Page Checkout Revamp, Seller Analytics Suite, Loyalty Points MVP), 5 teams, 26 tasks in mixed
states (including deliberately overdue ones), 7 task dependencies, 6 blockers (2 critical, open),
milestones, comments, notifications and a full activity history.

v1.1 seed data (so every new screen has something real to show):

| Item | Demo data |
| --- | --- |
| Sprints | `Aurora Sprint 14` (ACTIVE, 6 tasks, 320 h capacity), `Aurora Sprint 13` (COMPLETED, 5 tasks → velocity), `Seller Analytics Sprint 1` (ACTIVE), `Sprint 0` (COMPLETED) |
| Burndown / velocity | derived from the completed/active sprints above — no hardcoded points |
| Availability | `meera` 24 h/week capacity + 3 approved time-off windows (Sara, Vikram, Daniel) so the capacity math visibly differs per person |
| Workload | Sara Khan lands at ~150 % utilisation with 5 eligible teammates → several explainable recommendations |
| GitHub (mock mode) | connection `teampulse-demo-dev`, repositories `northwind/aurora-commerce`, `northwind/design-system`, `northwind/checkout-service` linked to projects, synced commits/PRs and 14 task links |
| Security log | login/refresh/revocation events for the seeded accounts |

---

## 9. Running the tests

### Backend — Pytest (136 tests)

```bash
cd backend
./.venv/bin/pytest                 # uses the teampulse_test database
```

Coverage by area:

| File | What it proves |
| --- | --- |
| `test_auth.py` | registration/role-of-first-user, weak & duplicate passwords, login, token errors, password change, deactivated users |
| `test_permissions.py` | role matrix, cross-organization isolation, manager read-vs-write, assignee-only edits |
| `test_projects.py` | validation, duplicate keys, search/filter/sort, pagination, delete guards, milestones |
| `test_teams.py` | creation, duplicate names, membership sync, team progress from team tasks |
| `test_tasks.py` | creation rules, deadline bounds, assignee/team mismatch, invalid progress & status, Kanban persistence, overdue flags, delete guard |
| `test_progress.py` | unit tests of the weighted formula (empty set, in-progress ≠ complete, weights, clamping) + API recomputation |
| `test_dependencies.py` | self/duplicate/cross-project rejection, direct & indirect cycles, blocked state, delayed prerequisites |
| `test_blockers.py` | reporting, notification fan-out, resolution audit, health impact |
| `test_notifications.py` | per-user scoping, unread counts, mark read/all, ownership checks |
| `test_analytics.py` | dashboard numbers from real rows, role scopes, workload thresholds, health rules, audit feed |
| `test_realtime.py` | WebSocket auth rejection, connect handshake, live task-assignment event, ping/pong, health endpoint, token-expiry grace window + in-band re-auth |
| `test_refresh_tokens.py` | rotation, revoke-on-logout, single/all device revocation, reuse detection revoking the family, session listing |
| `test_rate_limit.py` | login/register/refresh/change-password limits, `Retry-After`, per-identity isolation, audit of blocked attempts, reset behaviour |
| `test_sprints.py` | CRUD validation, one-active-sprint rule, activation snapshot, completion returning leftovers to the backlog, burndown points, velocity averages, backlog add/remove |
| `test_workload.py` | capacity math with time off, priority/urgency weighting, utilisation statuses, recommendation explanations + projected utilisation, apply permissions and no-auto-reassign |
| `test_github.py` | connect/status (token never echoed), repository linking rules, sync creating task links, manual link/unlink, webhook signature rejection, activity snapshot caching |
| `test_observability.py` | `/api/ready` checks, `X-Request-ID` / `X-Response-Time`, JSON log fields, error envelope shape |

### Frontend — Vitest + React Testing Library (25 tests)

```bash
cd frontend
npm test
```

Covers the API client (query building, token handling, error normalisation, network failure),
login (render, rejected credentials, submit), protected routes (redirect, role guard, authorised
render), task creation form validation and payload, Kanban rendering / card click / drag-drop
callback, dashboard KPI rendering plus error state, sprint metrics + burndown rendering and the
backlog → sprint call, workload utilisation/recommendation reasons with the explicit
approve-before-reassign flow (and its absence for developers), and the view-switch regression that
keeps the task list fetching when `skip` flips.

### End-to-end verification (live servers)

Two scripted verifications of the running stack (kept outside the repo test suite because they
mutate the dev database):

- **v1.0 flows — 25/25 checks:** login through the Vite proxy, dashboard metrics, health
  classification, project → team → task creation, Kanban move persistence, weighted progress
  recomputation (3/4 weight ⇒ 75 %), dependency creation, circular-dependency rejection, blocker
  report → health impact → resolution, notification counts, WebSocket authentication and a live
  `TASK_ASSIGNED` push, unauthenticated blocking, developer role restrictions.
- **v1.1 flows — 25/25 checks:** refresh rotation and reuse detection, session listing/revocation,
  `/api/ready`, `X-Request-ID`/`X-Response-Time`, sprint list/backlog/velocity/burndown, capacity
  with time-off windows, recommendations with ≥3 reasons, mock GitHub status/repositories/sync/
  activity/task links, and the security audit log (403 for a project manager, populated for an admin).
- **Browser flows:** Playwright drove the real UI (sprint planning + backlog moves, workload
  approvals, GitHub sync, task-level code links, admin security log) with **zero console errors**.

### Screenshots

```bash
cd frontend && npm run screenshots     # requires `npx playwright install chromium`
```

---

## 10. Screenshots

21 captures from the running application (viewports: 1440×980 desktop, 414×900 mobile), regenerated
by `npm run screenshots` with `console errors: none`.

| | |
| --- | --- |
| **Login** — split-screen auth with demo account shortcuts<br><img src="docs/screenshots/01-login.png" width="420"> | **Project manager dashboard** — KPIs, completion trend, status donut, at-risk projects with reasons<br><img src="docs/screenshots/02-dashboard-project-manager.png" width="420"> |
| **Projects** — searchable cards with progress, blockers, health, days remaining<br><img src="docs/screenshots/03-projects.png" width="420"> | **Project overview** — health reasons, recommendations, milestones, dependency risks<br><img src="docs/screenshots/04-project-overview.png" width="420"> |
| **Kanban board** — drag & drop persists status + ordering in PostgreSQL<br><img src="docs/screenshots/05-kanban-board.png" width="420"> | **Task dependencies** — prerequisites, dependents, blocked warnings, cycle-safe creation<br><img src="docs/screenshots/06-task-dependencies.png" width="420"> |
| **Blockers** — severity/status filters, resolution workflow, comments<br><img src="docs/screenshots/07-blockers.png" width="420"> | **Analytics** — trends, team/member progress, workload table with CSV export<br><img src="docs/screenshots/08-analytics.png" width="420"> |
| **Project health** — grouped by Delayed / At Risk / On Track with rules doc<br><img src="docs/screenshots/09-project-health.png" width="420"> | **Dark mode**<br><img src="docs/screenshots/10-dashboard-dark.png" width="420"> |
| **Developer dashboard** — personal workload and deadlines<br><img src="docs/screenshots/11-dashboard-developer.png" width="420"> | **Mobile layout** — responsive navigation and stacked cards<br><img src="docs/screenshots/12-mobile-dashboard.png" width="420"> |
| **Sprints (v1.1)** — pipeline, velocity, burndown vs ideal, sprint tasks and backlog<br><img src="docs/screenshots/13-sprints-burndown.png" width="420"> | **Workload (v1.1)** — weighted utilisation with time off, and explainable rebalancing recommendations<br><img src="docs/screenshots/14-workload-recommendations.png" width="420"> |
| **GitHub integration (v1.1)** — connection, linked repositories, recent commits and PRs with review/CI state<br><img src="docs/screenshots/15-github-integration.png" width="420"> | **Project code activity (v1.1)** — repository activity tab inside a project<br><img src="docs/screenshots/16-project-code-activity.png" width="420"> |
| **Task code links (v1.1)** — commits/PRs linked to a task, with the `TP-…` reference and suggestions<br><img src="docs/screenshots/17-task-code-links.png" width="420"> | **Security log (v1.1, admin)** — audit trail with type/severity filters<br><img src="docs/screenshots/18-security-log.png" width="420"> |
| **People (admin)** — role changes, deactivation and the enforced permission matrix<br><img src="docs/screenshots/19-users-admin.png" width="420"> | **Notification centre** — unread counts, type filters, mark as read<br><img src="docs/screenshots/20-notifications.png" width="420"> |
| **Teams** — progress, leaders, member counts and workload per team<br><img src="docs/screenshots/21-teams.png" width="420"> | |

---

## 11. Engineering decisions

### 11.1 Progress calculation (why it is trustworthy)

```
project_progress = Σ(weightᵢ × completionᵢ) / Σ(weightᵢ) × 100
completionᵢ = 1.0                      if task.status == COMPLETED
completionᵢ = clamp(progressᵢ,0,100)/100  otherwise
```

- **Weights default to 1.0** (`DEFAULT_TASK_WEIGHT`), so with no effort configured the metric is
  simply *share of completed work*; setting `weight = 3` for a large task makes it count three times.
- **An `IN_PROGRESS` task at 40 % contributes 40 % of its weight**, never 100 % — the classic
  dashboard lie this project avoids.
- **Zero-division safe**: an empty task set returns `0.0` (and health reports "no tasks yet").
- **Recomputed on read** (`progress_service.weighted_progress`) from current rows, so any change —
  status, progress, weight, new task, deleted task — is reflected immediately with no cached value
  to go stale. Team progress filters by `team_id`; individual progress by `assignee_id`.
- **A completed task cannot report < 100 %**: completing forces `progress = 100` and sets
  `completed_at`; reopening clears `completed_at` and drops progress below 100.

### 11.2 Dependency cycle detection

Edges are stored as `task_id → depends_on_task_id` ("this task depends on that prerequisite").
Before inserting an edge `A → B` the service loads the project's edge set, adds the candidate edge,
and runs an **iterative DFS from B looking for A**. If A is reachable, the insert would create a
cycle and is rejected with `409 dependency_cycle`. This is equivalent to "topological sort fails"
but short-circuits early, cannot hit recursion limits, and is O(V+E) per insert.

Additional guards: self-dependency (`422`), duplicate edge (`409`), cross-project edge (`422`)
and deletion of a task that other tasks depend on (`409`, forcing explicit dependency cleanup).
Dependent tasks are **never** auto-completed or auto-moved — a delayed prerequisite only raises a
schedule-risk flag, a notification, and lowers the health score.

### 11.3 Project health rules (rule-based, not AI)

`app/services/health_service.py` evaluates, in order:

| Classification | Rules (thresholds configurable via env) |
| --- | --- |
| **DELAYED** | deadline passed with open tasks · `≥ HEALTH_DELAYED_OVERDUE_TASKS` (5) overdue tasks · schedule variance `≤ -HEALTH_DELAYED_SCHEDULE_VARIANCE` (30 pts) |
| **AT_RISK** | any overdue task · unresolved critical blocker (+20) / high blocker (+10) · high-priority overdue tasks · variance `≤ -15 pts` · deadline within 7 days and progress < 75 % · open task waiting on delayed prerequisite · tasks marked `BLOCKED` |
| **ON_TRACK** | none of the above — also returned by definition for completed projects, cancelled projects and projects with no tasks |

Expected progress is a linear burn-down between `start_date` and `deadline`;
`schedule_variance = progress − expected_progress`. A health **score** starts at 100 and subtracts
weighted penalties. Every response carries `reasons[]` (why) and `recommendations[]` (what to do).
The UI shows both, e.g. *"Project At Risk: 3 tasks overdue and 1 critical blocker unresolved —
escalate critical blockers to the project manager."*

### 11.4 Role permissions

| Capability | ADMIN | PROJECT_MANAGER | TEAM_LEADER | DEVELOPER |
| --- | --- | --- | --- | --- |
| Manage users / roles / deactivation | ✅ | — | — | — |
| Create projects | ✅ | ✅ | — | — |
| Assign project manager | ✅ | self only | — | — |
| Edit / delete project | ✅ | own projects | — | — |
| View all projects | ✅ | ✅ (org-wide read) | participating | assigned only |
| Create teams, assign leaders | ✅ | own projects | — | — |
| Create / edit tasks | ✅ | own projects | teams they lead | — |
| Update status/progress | ✅ | ✅ | ✅ | own tasks only |
| Delete tasks | ✅ | ✅ | ✅ | — |
| Report blockers | ✅ | ✅ | ✅ | ✅ |
| Resolve blockers | ✅ | ✅ | ✅ | own reports |
| Organization analytics | ✅ | ✅ | team scope | personal scope |

Enforcement lives in `app/services/access.py` (`Permissions`) and is applied inside services, so a
crafted curl request cannot bypass the UI. Cross-organization access is impossible: every lookup is
scoped by `organization_id` and returns `403` rather than leaking existence.

### 11.5 Real-time update architecture

- One WebSocket per browser tab: `/ws?token=<jwt>`. The token is decoded *before* `accept()`;
  invalid or expired tokens are closed with code `4401`. Deactivated users get `4403`.
- `ConnectionManager` keeps `user_id → {sockets}`. `EventBroker` bridges sync service code to the
  asyncio loop with a `call_soon_threadsafe` queue, so services never need to be async.
- **Recipients are resolved server-side** (`notification_service.project_stakeholder_ids`): project
  manager, team leaders, team members, explicit project members and task assignees. A socket only
  ever receives events for data its user may read.
- Realtime is a *transport* for durability-first notifications: notifications and audit rows are
  committed to PostgreSQL first, then pushed. If a client is offline it still finds them in the
  notification centre on next load — no state exists only in the socket.
- The client auto-reconnects with backoff, sends heartbeats, refetches affected queries on events
  (`useRealtimeRefresh`) and toasts new notifications.

### 11.6 Token strategy: short-lived access + rotating refresh (v1.1)

v1.0 issued a 12-hour JWT. v1.1 keeps JWTs stateless but reduces the access-token lifetime to
30 minutes and adds an opaque refresh token whose **SHA-256 only** is stored:

```
login ──► access (30 min) + refresh (14 d, family F)
refresh ─► new access + new refresh (family F, rotated_from = previous)
reuse of a rotated token ─► whole family F revoked + CRITICAL security event
```

Rotation is what makes revocation real: a stolen refresh token is either already used (reuse
detected → family revoked) or expires. The frontend stores the pair, performs a **single-flight**
rotation when several requests 401 at once, and retries the original request once. Logout sends
the refresh token so the family dies server-side; `GET /api/auth/sessions` + `DELETE
/api/auth/sessions[/{id}]` give users control over their devices.

### 11.7 GitHub integration without touching a real account (v1.1)

A `GitHubClient` protocol has two implementations: `LiveGitHubClient` (official REST v3 over httpx
with ETag support, `X-RateLimit-*` parsing and typed errors) and `MockGitHubClient` (deterministic
fixtures, no network). `GITHUB_API_MODE` selects one; **the default and the entire test suite use
the mock**, so no external account is ever accessed and results are reproducible. PATs are
encrypted with Fernet (key derived from `SECRET_KEY` via HKDF-SHA256) and never returned.

Commits and PR titles link to tasks through the `TP-<first 8 hex of the task id>` convention
(`TP-6d891aff`). Links snapshot PR state, review state, merge state and CI state, and repository
activity is cached, so dashboards keep working during a GitHub outage or rate-limit window (the UI
marks the snapshot `stale`). Webhooks must carry a valid `X-Hub-Signature-256`; unsigned payloads
are rejected with 401 and audited.

### 11.8 Sprints: activation snapshots, completion is honest (v1.1)

One ACTIVE sprint per project (partial index + service check). Activation snapshots
`committed_points` from the current sprint contents, so adding scope afterwards cannot
retroactively improve velocity. Completing a sprint keeps finished work and **returns unfinished
tasks to the backlog** — it never marks anything complete on the user's behalf. Burndown is derived
from `completed_at` timestamps (no nightly job) and compares against a linear ideal line; velocity
is computed across closed sprints only.

### 11.9 Workload recommendations are arithmetic you can audit (v1.1)

```
weighted_load = remaining_hours × priority_factor × urgency_factor
utilisation   = weighted_load / effective_capacity × 100
effective_capacity = weekly_capacity × working_days/5 − time_off_hours
```

Priority factors (CRITICAL 1.6 / HIGH 1.3 / MEDIUM 1.0 / LOW 0.7) and urgency factors (overdue 1.3,
due ≤ 7 d 1.15) are **returned in the payload**, so the UI explains the number instead of asserting
it. The recommender is a deterministic greedy search over (task × eligible teammate) that keeps the
move maximising relief without pushing the receiver above the target, and emits projected
utilisation on both sides plus ≥3 reasons and a confidence. It only *recommends*: applying a move
requires a planner, re-validates state, writes an audit row, notifies both people and broadcasts an
event. There is no code path that reassigns work automatically.

### 11.10 Rate limiting, readiness and logs at the right size (v1.1)

- **Rate limiting** is a sliding window in `app/core/rate_limit.py` (login 10/5 min, register
  5/15 min, refresh 30/5 min, change-password 5/10 min) returning `429` + `Retry-After` and writing
  a `RATE_LIMITED` audit row. It is per-process — honest about being approximate behind multiple
  workers, with the Redis/edge migration path documented rather than assumed.
- **Readiness** (`/api/ready`) does real work: DB round-trip, Alembic head vs `alembic_version`,
  WebSocket manager, GitHub mode. A schema mismatch returns `503` naming `checks.migrations`, so a
  container that starts before migrations never receives traffic. `/api/health` keeps its v1.0
  liveness semantics.
- **Logging** is a ~60-line `JsonFormatter` on the standard library plus a request middleware
  (request id, user id, method, path, status, duration). Sentry is optional and a logged no-op
  without `SENTRY_DSN` — no dependency added for a feature that must stay optional.

### 11.11 Other decisions

- **Stateless JWT** for access (30 min) + rotating refresh tokens for revocation: scaling without
  giving up the ability to sign a device out (see 11.6).
- **Server-generated activity log**: the frontend never posts activity; it only reads it.
- **Uniform error envelope** so the UI can map `code` → copy (e.g. `dependency_cycle`).
- **Aggregate queries for lists** (`stats_service`) to avoid N+1 when rendering project/team grids.
- **Pagination everywhere** with a shared `Page[T]` schema.
- **Soft delete for users** (`is_active`) so historical assignments survive; hard delete for
  projects/teams/tasks with explicit guards.

---

## 12. Known limitations

- Notifications are delivered by an in-process broker — a multi-instance deployment would need a
  shared pub/sub (Redis) to fan out across pods. Documented rather than faked.
- No email delivery; notifications are in-app only.
- Effort is tracked in hours but no time-logging workflow (actual hours are edited directly).
- File attachments on tasks are not implemented.
- The rate limiter keeps counters **per process**; a multi-worker deployment enforces limits per
  worker (see `docs/OPERATIONS.md` §5 for the Redis/edge options).
- GitHub runs in **mock mode by default**; the live client is implemented and unit-tested against
  the documented REST contract, but switching it on requires an operator-supplied PAT (by design —
  no external account is accessed without authorisation).
- The workload recommender is a greedy heuristic over current utilisation, not a scheduler: it does
  not model skill specialisation, holidays beyond declared time off, or multi-sprint optimisation.
- Also inherited from v1.0: in-process WebSocket fan-out (needs Redis for multi-replica), no email
  delivery, no file attachments, actual hours edited directly instead of time logging.

---

## 13. Future enhancements

1. Redis pub/sub so WebSocket fan-out and rate-limit counters work across multiple API replicas.
2. GitHub App (instead of PATs) with installation-scoped tokens and per-repository permissions.
3. GitLab/Bitbucket adapters behind the same `GitHubClient`-style protocol.
4. Sprint retrospectives, capacity planning per sprint and carry-over trend reporting.
5. Delivery-date forecasting from historical throughput (explicitly statistical, never "AI").
6. Time logging with burnup charts and effort-vs-estimate accuracy.
7. Exportable PDF/CSV status reports for stakeholders.
8. Granular notification preferences per user and per event type.
9. Audit log export and SOC-style periodic access review workflows.
10. Skill-aware workload matching (the current recommender deliberately optimises utilisation only).

---

## 14. License

Released for portfolio and educational use. Demo credentials and seed data are fictional.
