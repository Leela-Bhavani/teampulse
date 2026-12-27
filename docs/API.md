# TeamPulse — API Reference (v1.1)

* Base URL: `http://localhost:8000/api` (dev) — the SPA reaches it through the Vite/nginx proxy at `/api`.
* Interactive docs: `/docs` (Swagger UI) and `/openapi.json`. **97 operations** are exposed.
* Auth: `Authorization: Bearer <access_token>` on everything except `/api/auth/login`,
  `/api/auth/register`, `/api/webhooks/github`, `/api/health`, `/api/ready`.
* Request tracing: send `X-Request-ID` to correlate logs; the API echoes it and always
  returns `X-Response-Time` in milliseconds.

### Error envelope

```json
{ "error": { "code": "forbidden", "message": "You cannot modify this project", "details": null } }
```

| Status | `code` examples | Meaning |
|---|---|---|
| 400 | `validation_error` | malformed body/query |
| 401 | `unauthorized`, `invalid_token`, `token_expired` | missing/expired credentials |
| 403 | `forbidden` | authenticated but not allowed (never trust the UI for this) |
| 404 | `not_found` | missing or not visible resource |
| 409 | `conflict`, `dependency_cycle` | state conflict (e.g. second active sprint) |
| 422 | `validation_error` | semantic validation (dates, ranges) |
| 429 | `rate_limited` | rate limit hit — honour `Retry-After` |
| 503 | `service_unavailable` | readiness failure |

---

## Authentication & sessions

| Method | Path | Notes |
|---|---|---|
| `POST` | `/api/auth/register` | creates the first admin of an organisation; returns the token pair |
| `POST` | `/api/auth/login` | returns `access_token`, `refresh_token`, `refresh_expires_in`, `user` |
| `POST` | `/api/auth/refresh` | rotates the refresh token (old one becomes invalid); reuse revokes the family |
| `POST` | `/api/auth/logout` | accepts `{refresh_token}` and revokes that session |
| `POST` | `/api/auth/change-password` | requires `current_password`; revokes other sessions |
| `GET` | `/api/auth/me` | current user profile |
| `GET` | `/api/auth/sessions` | live sessions: `ip_address`, `user_agent`, `issued_at`, `expires_at`, `current` |
| `DELETE` | `/api/auth/sessions/{session_id}` | revoke one device |
| `DELETE` | `/api/auth/sessions` | revoke every device |

Rate limits (per IP or user): login 10/5 min · register 5/15 min · refresh 30/5 min ·
change-password 5/10 min. Exceeding returns `429` + `Retry-After` and is audited.

## Users

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/users` | paginated directory (planners/admins) |
| `POST` | `/api/users` | admin creates a colleague |
| `GET` | `/api/users/{user_id}` | profile |
| `PATCH` | `/api/users/{user_id}` | admin/self update (role changes = admin only) |
| `PATCH` | `/api/users/me` | self-service profile update |
| `DELETE` | `/api/users/{user_id}` | deactivate (soft) |
| `GET` | `/api/users/{user_id}/workload` | per-user load snapshot |

## Projects, teams, milestones

| Method | Path | Notes |
|---|---|---|
| `GET`/`POST` | `/api/projects` | list (paginated, scoped to visibility) / create |
| `GET`/`PATCH`/`DELETE` | `/api/projects/{id}` | detail (progress, health), update, delete |
| `GET` | `/api/projects/{id}/members` | project stakeholders |
| `GET` | `/api/projects/{id}/health` | rule-based health report with reasons + recommendations |
| `GET` | `/api/analytics/projects/health` | health for every visible project |
| `GET`/`POST` | `/api/projects/{id}/milestones` | milestone list / create |
| `PATCH`/`DELETE` | `/api/projects/{id}/milestones/{mid}` | update / delete |
| `GET`/`POST` | `/api/teams` | teams list / create |
| `GET`/`PATCH`/`DELETE` | `/api/teams/{id}` | detail (members + capacity), update, delete |
| `PUT` | `/api/teams/{id}/members` | replace membership |

## Tasks, dependencies, blockers

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/tasks` | filters: `project_id`, `q`, `status`, `priority`, `assignee_id`, `overdue_only`, `sort_by`, `sort_dir`, pagination |
| `POST` | `/api/tasks` | planner-only; validates dates and assignee |
| `GET`/`PATCH`/`DELETE` | `/api/tasks/{id}` | detail / update / delete |
| `GET` | `/api/tasks/board?project_id=` | Kanban columns keyed by status |
| `PATCH` | `/api/tasks/{id}/status` | status transition (dependency rules enforced) |
| `PATCH` | `/api/tasks/{id}/progress` | 0–100; completing sets `COMPLETED` |
| `PATCH` | `/api/tasks/{id}/move` | drag-and-drop: status + position |
| `GET` | `/api/tasks/{id}/dependencies` | prerequisites, dependents, blocked state + reason |
| `GET`/`POST` | `/api/tasks/{id}/comments` | threaded notes |
| `POST` | `/api/dependencies` | create edge (cycle detection → `409 dependency_cycle`) |
| `DELETE` | `/api/dependencies/{id}` | remove edge |
| `GET` | `/api/dependencies/project/{id}/risks` | delayed upstream work endangering downstream tasks |
| `GET`/`POST` | `/api/blockers` | list (filter by project/task/status) / raise |
| `GET`/`PATCH`/`DELETE` | `/api/blockers/{id}` | detail / resolve / delete |
| `GET`/`POST` | `/api/blockers/{id}/comments` | discussion |

## Sprints (v1.1)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/sprints?project_id=` | sprint list with progress, points, days remaining |
| `POST` | `/api/sprints` | `{project_id, name, goal?, start_date, end_date, capacity_hours?}` |
| `GET`/`PATCH`/`DELETE` | `/api/sprints/{id}` | detail (tasks + burndown) / update / delete (planned only) |
| `POST` | `/api/sprints/{id}/activate` | starts the sprint, snapshots `committed_points`; one active per project (`409`) |
| `POST` | `/api/sprints/{id}/complete` | closes it; unfinished tasks return to the backlog (never auto-completed) |
| `GET` | `/api/sprints/{id}/burndown` | per-day `remaining_points` vs `ideal_points`, `on_track` |
| `GET` | `/api/sprints/velocity/{project_id}` | committed vs completed across completed sprints + averages |
| `GET` | `/api/sprints/backlog/{project_id}` | tasks with no sprint, open points |
| `POST` | `/api/sprints/{id}/tasks` | `{task_ids: [...]}` → moves tasks into the sprint |
| `DELETE` | `/api/sprints/{id}/tasks/{task_id}` | returns a task to the backlog |

Example — burndown point:

```json
{ "date": "2026-12-24", "remaining_points": 6.5, "ideal_points": 4.2, "completed_points": 3.5 }
```

## Workload (v1.1)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/workload/capacity?project_id=` | per-person load, capacity, utilisation %, status + horizon and priority factors |
| `GET` | `/api/workload/recommendations?project_id=` | explainable rebalancing suggestions (never applied automatically) |
| `POST` | `/api/workload/apply` | `{task_id, to_user_id, note?}` — planner approves a move; audited + notified |
| `GET` | `/api/workload/availability` | declared time-off windows for the caller |
| `POST` | `/api/workload/availability` | `{user_id?, start_date, end_date, hours_per_day, reason?}` |
| `DELETE` | `/api/workload/availability/{id}` | delete a window |
| `GET` | `/api/analytics/workload` | legacy alias kept for v1.0 dashboards |

Capacity entry:

```json
{
  "user_id": "…", "full_name": "Sara Khan", "role": "DEVELOPER",
  "open_tasks": 3, "weighted_load_hours": 71.9, "raw_estimate_hours": 48,
  "utilisation": 149.8, "status": "OVERLOADED",
  "capacity": { "capacity_hours_per_week": 40, "working_days": 14,
                "gross_capacity_hours": 80, "time_off_hours": 32,
                "effective_capacity_hours": 48 }
}
```

Recommendation:

```json
{
  "id": "…", "kind": "REASSIGN_TASK",
  "task_id": "…", "task_title": "Single-page checkout UI", "priority": "CRITICAL",
  "from_user_name": "Sara Khan", "from_utilisation": 149.8, "from_utilisation_after": 37.1,
  "to_user_name": "Rohit Verma", "to_utilisation": 27.0, "to_utilisation_after": 94.6,
  "reasons": [
    "Sara Khan is at 149.8% utilisation (71.9h weighted load across 3 open tasks vs 48.0h capacity over 14 days).",
    "'Single-page checkout UI' is CRITICAL priority, due 2026-12-24, with 26.0h remaining; urgency factor ×1.3 because it is overdue.",
    "Rohit Verma is at 27.0% (21.6h / 80.0h) and would reach 94.6% — inside the 100% target.",
    "Eligible because they are on the same team as the task; chosen as the best trade-off among 5 eligible teammate(s)."
  ],
  "confidence": 0.82
}
```

## GitHub integration (v1.1)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/github/status` | connection state, login, scopes, rate-limit snapshot, tracked repos |
| `POST` | `/api/github/connect` | `{token}` — stored encrypted, never returned again |
| `DELETE` | `/api/github/disconnect` | destroys the stored credential |
| `GET` | `/api/github/repositories` | repositories visible to the token, flagged `already_tracked` |
| `GET`/`POST` | `/api/projects/{id}/repositories` | linked repositories / link one (`{full_name}`) |
| `DELETE` | `/api/projects/{id}/repositories/{rid}` | unlink |
| `POST` | `/api/projects/{id}/github/sync` | refreshes commits/PRs, links references, returns counters + rate-limit left |
| `GET` | `/api/projects/{id}/github/activity` | recent commits, PRs (state, review, CI), summary, `stale` flag |
| `GET` | `/api/github/tasks/{task_id}` | links for a task, `task_reference` (e.g. `TP-6d891aff`), suggestions |
| `POST` | `/api/github/links` | `{task_id, repository_id, link_type, identifier}` — manual link |
| `DELETE` | `/api/github/links/{id}` | unlink |
| `POST` | `/api/webhooks/github` | `push`/`pull_request` events; requires `X-Hub-Signature-256` |

Reference syntax: a commit message or PR title containing `TP-<first 8 hex of the task id>`
links to that task. Webhook payloads without a valid HMAC signature are rejected (401) and
logged as `GITHUB_WEBHOOK_REJECTED`.

## Activity, notifications, security

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/activity` | project/task activity feed (server-generated summaries) |
| `GET` | `/api/activity/security` | **admin only** audit trail: filters `event_type`, `severity`, `search`, pagination |
| `GET` | `/api/notifications` | paginated notifications |
| `GET` | `/api/notifications/unread-count` | badge counter |
| `POST` | `/api/notifications/{id}/read` | mark one read |
| `POST` | `/api/notifications/read-all` | mark all read |

Security event types: `LOGIN_SUCCEEDED`, `LOGIN_FAILED`, `LOGOUT`, `REGISTERED`,
`TOKEN_REFRESHED`, `REFRESH_REUSE_DETECTED`, `SESSION_REVOKED`, `PASSWORD_CHANGED`,
`RATE_LIMITED`, `UNAUTHORIZED_ACCESS`, `GITHUB_CONNECTED`, `GITHUB_DISCONNECTED`,
`GITHUB_WEBHOOK_REJECTED`.

## Operations

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/health` | liveness; shape preserved from v1.0 |
| `GET` | `/api/ready` | DB round-trip, migration head, WebSocket manager, GitHub mode → 200/503 |

```json
{ "status": "ready", "checks": { "database": "ok", "migrations": "e031c34bc765",
  "websocket": "ok", "github_mode": "mock" }, "version": "1.1.0" }
```

## WebSocket protocol

`ws://<host>/ws?token=<access_token>` (also accepts `Authorization: Bearer`).

| Direction | Message | Meaning |
|---|---|---|
| server | `{"type":"connected","user_id":…}` | accepted |
| client | `{"type":"ping"}` → server `{"type":"pong"}` | heartbeat |
| server | `{"type":"notification","payload":{…}}` | new notification |
| server | `{"type":"task:updated" \| "sprint:activated" \| "github:synced" \| …}` | cache invalidation hints |
| server | `{"type":"token_expired"}` | token expired; a refresh is accepted briefly |
| client | `{"action":"refresh","token":"<new access token>"}` → server `{"type":"reauthenticated"}` | re-auth in place |
| server | `{"type":"unauthorized"}` then close `4401` | invalid token / not re-authenticated in the grace window |
| server | close `4403` | authenticated but not permitted for the connection |
