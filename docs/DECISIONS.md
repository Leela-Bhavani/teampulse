# TeamPulse — Engineering Decisions & Technical Challenges (v1.1)

Written as a decision record: the problem, the options considered, the choice, and what it
costs. Every item here is implemented in the repository unless explicitly marked as a
deliberate non-goal.

---

## D1. Refresh-token rotation without breaking existing sessions

**Problem.** v1.0 issued one long-lived access token. Adding refresh tokens is easy; doing it
without logging everybody out, without enabling replay, and without a token table that grows
unbounded is not.

**Options.** (a) keep a single long-lived JWT; (b) refresh tokens with rotation and reuse
detection; (c) opaque session ids server-side only.

**Decision.** (b). The access token stays a short-lived JWT (30 min, no DB hit on the hot
path). The refresh token is an opaque 43-char secret; only its SHA-256 is stored, together
with `family_id`, `rotated_from`, `used_at`, `revoked_at`, `ip_address`, `user_agent`.

**Consequences.** Every refresh rotates and revokes the previous token. Presenting an
already-used token is *reuse*: the whole family is revoked, a CRITICAL security event is
written and the client must log in again. `GET /api/auth/sessions` exposes live sessions so
users can revoke a device themselves. Cost: one extra write per refresh (acceptable at this
scale) and a table that needs an occasional cleanup job (documented in OPERATIONS).

**Trap that cost time.** Tests that assert session counts broke as soon as other tests
refreshed tokens — the assertions had to become relative (`>= 1`, or count only the
fixture's own sessions). Absolute counts in auth tests are a trap.

---

## D2. GitHub integration without touching a real account

**Problem.** The requirement is the official GitHub API, but no external account may be used
without authorisation, and the test suite must be hermetic.

**Decision.** A `GitHubClient` protocol with two implementations:

* `LiveGitHubClient` — official REST v3 over httpx: PAT bearer auth, ETag conditional
  requests, `X-RateLimit-*` parsing, `Retry-After` handling, typed error mapping
  (`GitHubAuthError`, `GitHubRateLimitExceeded`, `GitHubApiError`).
* `MockGitHubClient` — deterministic fixtures, zero network. Selected by `GITHUB_API_MODE`
  (default `mock`).

Everything above the client (linking rules, sync, caching, webhooks, UI) is exercised against
the mock, so the only untested surface is HTTP itself. The live path is enabled by an
operator with their own token — no credential is ever committed, and the API never returns a
token after `POST /api/github/connect`.

**Token storage.** Fernet encryption with a key derived from `SECRET_ENC_KEY` (falling back to
`SECRET_KEY`) via HKDF-SHA256 with a purpose-specific salt, so the encryption key is never equal to
the JWT signing key. Consequence: rotating that material invalidates stored PATs unless
`SECRET_ENC_KEY` is pinned — documented in OPERATIONS §1.

**Rate limits.** Snapshots are persisted per connection (`rate_limit_remaining/limit/reset_at`)
and surfaced in `/api/github/status`; syncs return `429 github_rate_limited` with
`Retry-After`. Repository activity is **cached** (`activity_cache` + `activity_cached_at`),
so dashboards keep rendering during an outage or a rate-limit window; the UI marks the
snapshot `stale`.

---

## D3. Linking commits and PRs to tasks

**Problem.** GitHub has no idea about TeamPulse task ids, and a "link everything" heuristic
creates noise.

**Decision.** An explicit, human-friendly convention: `TP-<first 8 hex of the task UUID>`
(`TP-6d891aff`). The reference is extracted from commit messages and PR titles during sync
and from webhook payloads. Links are stored in `github_links` with the PR state, review
state, merge state and CI state **snapshotted**, so a task page can show "PR merged, review
approved, CI success" without a live API call.

**Consequence.** A sync never guesses: no reference ⇒ no link. Manual linking
(`POST /api/github/links`) and suggestions (references present in the cache but not yet
linked, e.g. after an unlink) cover the rest. Suggesting is read-only; accepting is one click
and audited.

---

## D4. One ACTIVE sprint per project, and honest completion

**Problem.** Sprint tools usually let you create impossible states (two active sprints, a
completed sprint with open tasks that silently become "done").

**Decision.** Activation is a transition, not a flag: `POST /activate` snapshots
`committed_points` from the current contents, so later scope changes cannot retroactively
improve velocity. A partial unique index plus a service check enforce one active sprint.
Completion records `completed_at`, keeps completed tasks, and **returns unfinished tasks to
the backlog** — it never marks anything complete on the user's behalf.

**Consequence.** Velocity compares committed vs completed for closed sprints only; the
carry-over is visible as `carried_over_points` instead of hidden. Burndown is derived from
`completed_at` timestamps rather than a nightly snapshot job, so it works retroactively and
needs no scheduler.

---

## D5. Workload recommendations: explainable, never automatic

**Problem.** "Smart distribution" often means an opaque score and an automatic reassignment
that surprises the team.

**Decision.** A deterministic, inspectable model:

```
weighted_load = remaining_hours × priority_factor × urgency_factor
utilisation   = weighted_load / effective_capacity
effective_capacity = weekly_capacity × working_days/5 − time_off_hours
```

Priority factors (CRITICAL 1.6 / HIGH 1.3 / MEDIUM 1.0 / LOW 0.7) and urgency factors
(overdue 1.3 / due ≤7 days 1.15) are returned with the payload, so the UI can explain the
number. The recommender is a greedy search over (task × eligible teammate) that keeps the
move maximising relief without pushing the receiver above the target; it emits ≥3 reasons,
before/after utilisation on both sides, blockers and a confidence value.

**Non-negotiable:** it only *recommends*. `POST /api/workload/apply` re-validates state,
requires a planner, writes an activity row, notifies both people and broadcasts a realtime
event. There is no code path that reassigns work automatically.

**Consequence.** The engine is O(overloaded × tasks × teammates) per request — trivial at
team scale, and cheap to explain to a reviewer. Not a scheduler, and it says so.

---

## D6. Rate limiting inside the app instead of Redis

**Problem.** Requirement: rate limiting on auth endpoints. Adding Redis is a new
infrastructure dependency for a feature that protects four low-volume routes.

**Decision.** A sliding-window limiter in `app/core/rate_limit.py`, keyed by route bucket +
identity (IP for anonymous, user id when authenticated), returning `429` with `Retry-After`
and writing a `RATE_LIMITED` audit row. Limits: login 10/5 min, register 5/15 min,
refresh 30/5 min, change-password 5/10 min.

**Consequence / honesty.** Per-process counters mean a multi-worker deployment enforces the
limit per worker rather than globally. That is documented in OPERATIONS §5 with the migration
path (Redis-backed store or edge `limit_req`) instead of being hidden. Tests call
`reset_rate_limits()` in a fixture so suites are deterministic — without it, the login tests
starve each other.

---

## D7. WebSocket auth: expiry without a reconnect storm

**Problem.** A JWT-authenticated WebSocket that lives longer than the token either dies
abruptly mid-session or keeps a stale authorisation forever.

**Decision.** Validate before `accept()`. When the token expires, send `{"type":"token_expired"}`,
allow a short grace window, and accept an in-band `{"action":"refresh","token":"…"}`; if that
does not come, close with 4401. Authorisation is re-evaluated for every broadcast (a user
only receives events for entities they may view), so a permission downgrade takes effect on
the next event, not the next login.

**Consequence.** The frontend keeps a single socket across token rotations; the grace window
is a compromise between "no stale sockets" and "no reconnect per 30 minutes" and is covered
by two dedicated tests.

---

## D8. Structured logging on the standard library

**Problem.** Requirement: structured backend logging and error monitoring "where practical".
Adding `structlog` or `sentry_sdk` pulls dependencies and configuration into a portfolio
project that must stay easy to run.

**Decision.** A 60-line `JsonFormatter` on `logging` plus a request middleware emitting
`request_id`, `user_id`, `method`, `path`, `status`, `duration_ms`, `service`, `environment`,
`version`; `contextvars` carry the request/user id into service-layer logs. Sentry is a
no-op unless `SENTRY_DSN` is set; with a DSN the same hooks report exceptions. `X-Request-ID`
is echoed (and generated when absent) and is reused in `security_events.request_id`, so a log
line, an audit row and a client report can be correlated.

**Consequence.** Nothing to install, nothing to configure, JSON on demand
(`LOG_FORMAT=text` for humans). Cost: no sampling/APM — stated in the README's limitations.

---

## D9. Readiness vs liveness

**Decision.** `/api/health` keeps its v1.0 shape and semantics (liveness). `/api/ready` is new
and does real work: DB round-trip, **Alembic head vs `alembic_version`**, WebSocket manager
alive, GitHub mode. A schema mismatch returns `503` naming `checks.migrations`.

**Why it matters.** The most common "works locally, fails on deploy" failure in this class of
app is a container reaching traffic before migrations run. The readiness check turns that
into a failed deploy instead of a wave of 500s. The one-shot `migrate` compose service
removes the race entirely.

---

## D10. Frontend token handling and the single-flight refresh

**Problem.** With 30-minute access tokens, any page that fires six parallel requests at
minute 31 gets six 401s and six refresh attempts — five of which use an already-rotated
token and trigger reuse detection.

**Decision.** `services/api.ts` keeps the pair in storage, exposes a **single-flight**
`rotateRefreshToken()` (concurrent callers await the same promise), and `request()` retries
the original request once after a successful rotation. Auth endpoints are excluded from the
retry to avoid loops.

**Consequence.** One rotation per expiry, no reuse false-positives. Logout sends the refresh
token so the family is revoked server-side; `localStorage` is cleared even if the audit call
fails.

---

## D11. Fixing the skipped-query bug instead of working around it

**Finding.** While verifying the new pages, the task list view stayed empty when opened after
changing the project. Root cause: `useQuery` treated `skip` as a render-time flag, not a
dependency, so a query that was gated while the caller's other deps changed never re-fetched.

**Decision.** Include `Boolean(options.skip)` in the effect dependency list (all call sites use
fixed-length dep arrays, so this is safe) and add a regression test that asserts the list
endpoint is called on view switch.

**Why it belongs in this document.** It is exactly the class of bug that "the pages render"
hides: the UI showed an empty state, not an error. Verification had to include driving the
real browser flow — screenshots alone would have missed it.

---

## D12. Permissions re-audit (v1.1)

**Decision.** No endpoint trusts the client. Every route resolves the actor, then a service
calls `Permissions.assert_*`; the security-relevant additions are:

* security audit log → `ADMIN` only (PM explicitly 403, asserted by test);
* workload apply → `ADMIN`/`PROJECT_MANAGER`/`TEAM_LEADER`;
* repository linking → project manager of that project or admin; connecting a GitHub account
  is self-only (a manager can never read someone else's token);
* sprint planning → planners; developers can still update their own tasks;
* webhook endpoint → HMAC signature, no user context, tenant attributed through the repository.

**Consequence.** Hiding buttons in React is cosmetic; the matrix in
[`ARCHITECTURE.md`](ARCHITECTURE.md) §6.5 is what the tests assert.

---

## D13. Deliberate non-goals

| Not built | Why |
|---|---|
| Redis / Celery / background workers | no feature needs async queues; sync + webhooks suffice |
| Sentry SDK as a hard dependency | optional DSN keeps installs trivial (D8) |
| Auto-reassignment of overloaded people | explicitly forbidden by the brief (D5) |
| Auto-completion of dependent tasks | explicitly forbidden; dependency rule blocks instead (v1.0 D2) |
| ML-based forecasting | the health/workload engines are rule-based on purpose; fake AI claims were rejected |
| GitHub App (instead of PAT) | PATs keep the demo self-service; an App would need an operator-owned registration |

---

## D14. Verification discipline

Every phase ended with the same gate, and the results are reproducible:

```bash
cd backend  && ./.venv/bin/pytest -q          # 136 passed
cd frontend && npx vitest run                 # 25 passed (8 files)
                npx tsc --noEmit              # clean
                npx vite build                # clean, code-split
node scripts/screenshots.mjs                  # 18 screenshots, "console errors: none"
```

Live smoke (`25/25` checks) additionally exercised refresh rotation + reuse detection,
`/api/ready`, sprints/burndown/velocity, capacity with time-off, ≥3-reason recommendations,
mock GitHub status/repos/activity/links and the admin-only security log against the running
API and seeded PostgreSQL database. Claims in the README are limited to what these commands
actually did on this machine.
