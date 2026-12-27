# TeamPulse — Enhancement Plan & Delivery Checklist (v1.1)

Working document for the v1.1 enhancement round. Every item is checked only after
implementation **and** verification (tests executed, endpoints exercised, behaviour seen in the
running application).

Legend: `[x]` implemented + verified · `[~]` implemented, verification pending · `[ ]` not started

---

## 0. Baseline (must not regress) — done

- [x] Backend suite green before changes: 78 tests
- [x] Frontend suite green before changes: 18 tests
- [x] `tsc --noEmit` clean, `vite build` clean
- [x] Live E2E script: 25/25 checks (re-run after the v1.1 work: still 25/25)
- [x] Existing API contract preserved — every new field/endpoint is additive; v1.0 flows re-verified
- [x] Backend suite after v1.1: **136 tests** · Frontend: **25 tests** (8 files)

---

## 1. GitHub integration — done

- [x] `GitHubConnection` model — per-user PAT, encrypted at rest (Fernet key derived from `SECRET_KEY` via HKDF-SHA256)
- [x] Token never echoed by any endpoint (only `github_login`, `scopes`, `connected_at`, `last_used_at`, rate-limit state)
- [x] `GitHubRepository` — repository ⇄ project association (unique per org + `full_name`)
- [x] `GitHubLink` — commits and pull requests linked to tasks, with PR state, review state, merge state, CI state
- [x] `GitHubClient` abstraction: `LiveGitHubClient` (official REST v3 over httpx, ETags, `X-RateLimit-*`, `Retry-After`) +
      `MockGitHubClient` (`GITHUB_API_MODE=mock`, deterministic fixtures — no network, no external account)
- [x] Rate-limit handling: remaining/limit/reset persisted per connection, `429 github_rate_limited`, cached snapshots marked stale in the UI
- [x] `POST /api/github/connect`, `DELETE /api/github/disconnect`, `GET /api/github/status`
- [x] `GET /api/github/repositories` (available repositories, flagged `already_tracked`)
- [x] `GET/POST /api/projects/{id}/repositories`, `DELETE /api/projects/{id}/repositories/{rid}`
- [x] `GET /api/projects/{id}/github/activity` — repository activity for project dashboards
- [x] `GET /api/github/tasks/{task_id}` — linked PRs/commits + suggestions matched on `TP-<task-ref>`
- [x] `POST /api/github/links`, `DELETE /api/github/links/{id}`
- [x] `POST /api/projects/{id}/github/sync` — refresh, link references, counters, rate-limit state
- [x] `POST /api/webhooks/github` — HMAC-SHA256 signature verification, auto-link on `push`/`pull_request`
- [x] Permissions: connect = self only; repository linking = project manager/admin; activity = project viewers
- [x] UI: GitHub page (connect/status/repositories/sync/activity), project **Code activity** tab, task **Code** tab with link/unlink
- [x] Verification: `tests/test_github.py` (17 tests) + live smoke (status/repositories/sync/activity/task links) + browser flow
      (unlink → suggestion → re-link through the UI, no console errors)

## 2. Agile sprint management — done

- [x] `Sprint` model (name, goal, status, start/end, capacity, committed/completed points, timestamps) + `tasks.sprint_id`,
      `tasks.sprint_position`
- [x] Sprint CRUD with validation (date order, one ACTIVE sprint per project, no delete while active)
- [x] Backlog view (tasks without a sprint) and assign/unassign tasks
- [x] Sprint progress: committed/completed points, task counts, blocked tasks, days remaining, % complete
- [x] Burndown: per-day remaining scope derived from `completed_at` vs linear ideal + `on_track` verdict
- [x] Completion analytics: committed vs completed vs carried-over; velocity across completed sprints with averages
- [x] Endpoints: `/api/sprints…`, `POST /{id}/activate`, `POST /{id}/complete`, `GET /backlog/{project_id}`,
      `GET /velocity/{project_id}`, `GET /{id}/burndown`, `POST /{id}/tasks`, `DELETE /{id}/tasks/{task_id}`
- [x] Completion never auto-completes tasks — unfinished work returns to the backlog
- [x] Verification: `tests/test_sprints.py` + live smoke + browser flow (Aurora Sprint 14 burndown, backlog add → return)
      + `src/test/sprints.test.tsx`

## 3. Smart workload distribution — done

- [x] Capacity model: `users.capacity_hours_per_week` + `user_time_off` windows (availability)
- [x] Load model: remaining hours × priority weight × due-date urgency, utilisation %, effective capacity with time off
- [x] Recommendation engine: deterministic, explainable, greedy rebalancing with projected utilisation on both sides
- [x] Recommendations never mutate data — explicit `POST /api/workload/apply` by a planner only, audited + notified
- [x] `GET /api/workload/capacity`, `GET /api/workload/recommendations`, `POST /api/workload/apply`,
      `GET/POST/DELETE /api/workload/availability…`
- [x] UI: Workload page (utilisation table with time off, recommendation reasons, approve-to-reassign confirm, availability form)
- [x] Verification: `tests/test_workload.py` + live smoke (`Sara Khan 149.8% → Rohit Verma 27.0% → 94.6%`, ≥3 reasons)
      + `src/test/workload.test.tsx` (approve flow + developer can't approve)

## 4. Security enhancements — done

- [x] Refresh-token rotation with reuse detection (family revocation) + `refresh_tokens` table (SHA-256 only)
- [x] Revocation: logout, single-session revoke, revoke-all; `GET /api/auth/sessions`
- [x] Short-lived access tokens (30 min default) + transparent single-flight refresh in the frontend client
- [x] Rate limiting on `/auth/login`, `/auth/register`, `/auth/refresh`, `/auth/change-password` (429 + `Retry-After`, audited)
- [x] WebSocket auth review: token validated pre-accept, expiry grace window + in-band re-auth, close 4401/4403
- [x] Administrative audit logging: `security_events` with IP/user-agent/request-id/severity, admin-only endpoint + UI page
- [x] Authorization review of every existing rule (matrix in `docs/ARCHITECTURE.md` §6.5, asserted by `test_permissions.py`)
- [x] Verification: `tests/test_refresh_tokens.py`, `tests/test_rate_limit.py`, WS tests, live smoke (rotation, reuse detection,
      security log 403 for PM / populated for admin), session panel in the UI

## 5. Deployment & observability — done

- [x] Structured JSON logging with request id, user id, latency, status (`app/core/logging.py` + middleware)
- [x] `X-Request-ID` propagation + `X-Response-Time`
- [x] `/api/health` (liveness, v1.0 shape preserved) and `/api/ready` (DB + migration head + WebSocket manager + GitHub mode)
- [x] Optional Sentry error monitoring (`SENTRY_DSN`, logged no-op when unset)
- [x] Production compose (`docker-compose.prod.yml`): db → one-shot `migrate` → gunicorn+UvicornWorker backend (non-root,
      healthcheck, recycling) → nginx with CSP/security headers, gzip, SPA fallback, `/api` + `/ws` proxy
- [x] `backend/gunicorn.conf.py`, `backend/Dockerfile.prod`, `backend/requirements-prod.txt`, `frontend/Dockerfile.prod`,
      `frontend/nginx.prod.conf`, `.env.production.example`
- [x] Backup/restore scripts + documented RPO/RTO procedure, verified with a real pg_dump/pg_restore round trip
      (`users=16 tasks=26 sprints=4 github_links=14 security_events=6`, `alembic_version=e031c34bc765`)
- [x] Verification: `tests/test_observability.py`, live smoke (`/api/ready`, headers), backup → restore drill

## 6. Documentation — done

- [x] README updated (v1.1 features, 97-operation endpoint tables, migration chain, config, tests, 21 screenshots, decisions)
- [x] [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) — topology, layers, module map, data model, request lifecycle, security, permissions,
      sprints/workload design, observability, testing strategy
- [x] [`docs/API.md`](API.md) — every endpoint, payload examples, error envelope, rate limits, WebSocket protocol, security events
- [x] [`docs/MIGRATIONS.md`](MIGRATIONS.md) — chain, what v1.1 adds, apply/rollback, house rules
- [x] [`docs/OPERATIONS.md`](OPERATIONS.md) — configuration, dev/prod deployment, health & readiness, rate limiting at scale,
      backup/recovery runbook, incident playbooks, routine checks
- [x] [`docs/DECISIONS.md`](DECISIONS.md) — engineering decisions & technical challenges (D1–D14)
- [x] This checklist kept up to date; completion claimed only after the verification gate below

---

## Verification gate (executed for this round)

```
backend   ./.venv/bin/pytest -q                     → 136 passed  (~60 s)
frontend  npx vitest run                            → 25 passed, 8 files
          npx tsc --noEmit                          → clean
          npx vite build                            → clean (code-split: react / charts / icons / per-page chunks)
scripts   node frontend/scripts/screenshots.mjs     → 21 screenshots, console errors: none
live      /tmp/smoke_v11.py (outside the repo)      → 25/25 checks
backup    scripts/backup.sh → scripts/restore.sh    → checksum verified, row counts + migration head matched
browser   Playwright flow checks                    → sprints, workload approval, github sync, task links, security log
```

---

## Non-negotiable constraints honoured

- **No external GitHub account is accessed and nothing is deployed externally.** The mock client is
  the default (`GITHUB_API_MODE=mock`); the live client only runs when an operator supplies a token
  they own. All deployment artefacts were validated locally (config reviewed, scripts executed);
  no external service was contacted.
- **Existing modules are extended, not rewritten.** `task_service`, `progress_service`,
  `analytics_service`, `health_service`, `access.Permissions` keep their public functions and
  semantics; v1.0 endpoints and payloads are unchanged (additive fields only).
- **Every new table arrives through an Alembic migration** (`e031c34bc765`), exercised in both
  directions, and the test suite was run after each phase.
- **No automatic reassignment, no automatic task completion, no frontend-generated audit rows** —
  enforced in the service layer and covered by tests.
- **No fake claims:** the workload and health engines are documented rule-based arithmetic; the
  rate limiter's per-process limitation and the mock-by-default GitHub mode are stated openly in
  the README limitations and `docs/OPERATIONS.md`.
