# TeamPulse — Deployment, Observability & Recovery Runbook

Audience: whoever deploys or operates TeamPulse. Everything below was executed locally
against the real stack (Postgres + uvicorn + Vite/nginx) while building v1.1; nothing here
is aspirational.

---

## 1. Configuration

Copy the template and fill in real values — never commit the result:

```bash
cp .env.production.example .env.production
```

### Required

| Variable | Example | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://teampulse:…@db:5432/teampulse` | psycopg 3 driver |
| `SECRET_KEY` | 48+ random bytes (`openssl rand -hex 32`) | signs JWTs **and** derives the GitHub encryption key |
| `ENVIRONMENT` | `production` | switches log verbosity / docs |
| `CORS_ORIGINS` | `https://teampulse.example.com` | comma-separated, exact origins |

### Security

| Variable | Default | Notes |
|---|---|---|
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | short-lived by design |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `14` | rotation on every use |
| `RATE_LIMIT_ENABLED` | `true` | see §5 |
| `GITHUB_WEBHOOK_SECRET` | — | must match the GitHub webhook config |

### GitHub integration

| Variable | Default | Notes |
|---|---|---|
| `GITHUB_API_MODE` | `mock` | `mock` = deterministic fixtures, **no network**; `live` = official REST API |
| `GITHUB_API_BASE_URL` | `https://api.github.com` | override for GitHub Enterprise |
| `SECRET_ENC_KEY` | derived from `SECRET_KEY` | pin it (and keep it stable) so rotating `SECRET_KEY` does not orphan stored PATs |

`GITHUB_API_MODE=mock` is the reviewed default: the demo, the test suite and the CI never
contact an external account. Flipping to `live` requires an operator to supply a PAT the
organisation owns (`POST /api/github/connect`) — the token is encrypted with Fernet
(HKDF-SHA256 from `SECRET_KEY`) and is never returned by any endpoint.

### Observability

| Variable | Default | Notes |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `WARNING` in tests |
| `LOG_FORMAT` | `json` | `text` for local readability |
| `SENTRY_DSN` | unset | when unset, error monitoring is a logged no-op |
| `WEB_CONCURRENCY` | `4` | gunicorn workers |

---

## 2. Development

```bash
./scripts/dev_postgres.sh          # local PostgreSQL (data dir under /tmp; re-runnable)
cd backend && ./.venv/bin/python -m app.seed.seed --force
./.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
cd ../frontend && npm run dev      # http://localhost:5173 (proxies /api + /ws)
```

## 3. Production

```bash
cp .env.production.example .env.production     # fill in secrets
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
docker compose -f docker-compose.prod.yml ps   # db + migrate (exited 0) + backend + frontend
curl -fsS http://localhost:8080/api/ready      # {"status":"ready", …}
```

What the stack gives you:

* **db** — PostgreSQL 16 with a named volume, healthcheck, log rotation.
* **migrate** — one-shot `alembic upgrade head`, exits 0, must precede `backend`.
* **backend** — non-root user, `gunicorn -c gunicorn.conf.py` with `UvicornWorker`,
  `max_requests=2000` (+ jitter) so worker memory is recycled, healthcheck on `/api/health`.
* **frontend** — nginx serving the built SPA: gzip, immutable asset caching, SPA fallback,
  `/api` and `/ws` proxy, CSP + `X-Content-Type-Options` + `X-Frame-Options` +
  `Referrer-Policy` + `Permissions-Policy`, `server_tokens off`.

Resource limits and restart policies are declared in the compose file; logs are rotated
(`max-size=10m`, `max-file=3`).

---

## 4. Health & readiness

| Endpoint | Use | Behaviour |
|---|---|---|
| `/api/health` | liveness probe | always 200 while the process serves traffic; shape preserved from v1.0 |
| `/api/ready` | readiness / deploy gate | DB round-trip, Alembic head vs DB revision, WebSocket manager, GitHub mode. `503` if anything fails, naming the failing check |

Point the orchestrator's readiness probe at `/api/ready` and its liveness probe at
`/api/health`: a database outage then removes the pod from the load balancer without
killing it, allowing recovery.

---

## 5. Rate limiting in a multi-instance deployment

`app/core/rate_limit.py` keeps counters in process memory. That is correct for one process
and *approximate* behind a load balancer (each worker enforces the limit independently).
Options, in order of effort:

1. **Keep it** — limits are low-volume guard rails for auth endpoints; per-worker enforcement
   already stops credential stuffing from a single source.
2. **Move the counter store to Redis** (`RATE_LIMIT_STORE=redis`) — the limiter exposes the
   same interface; only the storage backend changes. Redis is intentionally *not* a
   dependency of the current build.
3. **Push the coarse limit to the edge** (nginx `limit_req`) and keep the app-level limiter
   for per-account rules.

Audit rows are written for every rate-limit hit (`RATE_LIMITED`), so abuse is visible in the
admin security log regardless of the strategy chosen.

---

## 6. Backup & recovery runbook

### 6.1 Schedule

| Job | Command | Recommended cadence | Retention |
|---|---|---|---|
| Logical backup | `scripts/backup.sh` | every 6 h + before any migration | `RETAIN_DAYS` (default 14) |
| Off-site copy | `cp backups/*.dump /backup/remote/` | daily | 30 days |
| Restore drill | `scripts/restore.sh <dump> --target-url …` | monthly | — |

**Targets:** RPO ≤ 6 h (last dump), RTO ≤ 15 min (measured: 116 KB dump restored in ~2 s).

### 6.2 Backup

```bash
DATABASE_URL=postgresql+psycopg://teampulse:***@localhost:5432/teampulse \
BACKUP_DIR=./backups RETAIN_DAYS=14 ./scripts/backup.sh
# → backups/teampulse-20261227T112233Z.dump  (+ .sha256, pruned older than 14 days)
```

The script uses `pg_dump -Fc` (custom format: allows selective restore and parallel jobs),
writes a SHA-256 sidecar, and fails the job if the dump is empty.

### 6.3 Restore

```bash
# restore into a scratch database first — never straight over production
createdb -p 5433 teampulse_restore_check
TARGET_DATABASE_URL=postgresql+psycopg://teampulse:***@localhost:5433/teampulse_restore_check \
  ./scripts/restore.sh backups/teampulse-20261227T112233Z.dump --clean

# verify row counts + schema revision
psql -p 5433 teampulse_restore_check -c "select count(*) from users;"
psql -p 5433 teampulse_restore_check -c "select version_num from alembic_version;"
```

Verified output of the drill executed in this repository:

```
sha256 verified: teampulse-20261227T112233Z.dump
restore complete → users=16 tasks=26 sprints=4 github_links=14 security_events=6
alembic_version = e031c34bc765
```

### 6.4 Promoting a restore

```bash
docker compose -f docker-compose.prod.yml stop backend frontend
TARGET_DATABASE_URL="$DATABASE_URL" ./scripts/restore.sh <dump> --clean
docker compose -f docker-compose.prod.yml up -d backend frontend
curl -fsS http://localhost:8080/api/ready
```

`--clean` drops and recreates the objects, so the restored database matches the dump exactly
(including `alembic_version`). If the dump predates the current head, run
`alembic upgrade head` afterwards — the one-shot `migrate` service does this automatically
on the next `up`.

---

## 7. Incident playbooks

**Login failures spike / credential stuffing**
1. `GET /api/activity/security?event_type=LOGIN_FAILED&severity=WARNING` (admin).
2. Confirm `RATE_LIMITED` rows carry the source IPs.
3. Block at the edge; force password resets for affected accounts (admin `PATCH /api/users/{id}`).

**Suspected token theft**
1. Look for `REFRESH_REUSE_DETECTED` — this already revoked the token family.
2. `GET /api/auth/sessions` for the affected user; `DELETE /api/auth/sessions` to sign out everywhere.
3. Rotate `SECRET_KEY` (invalidates all access tokens) and `SECRET_ENC_KEY`
   with a re-encryption step if integration tokens are involved.

**GitHub rate limit exhausted**
1. `/api/github/status` shows `rate_limit_remaining` / `rate_limit_reset_at`.
2. Syncs return `429 github_rate_limited` with `Retry-After`; cached activity keeps rendering
   (the UI flags snapshots as `stale`).
3. Wait for the reset window, or raise the PAT's limit; webhooks keep working meanwhile.

**Workload recommendations look wrong**
1. `GET /api/workload/capacity` — inspect `priority_factors`, horizon and per-person capacity.
2. Check `user_time_off` rows (they reduce effective capacity) and task estimates.
3. Recommendations are advisory only: nothing changes until a planner calls `/api/workload/apply`.

---

## 8. Routine checks

```bash
# every deploy
curl -fsS $BASE/api/ready
curl -fsS $BASE/api/health

# daily
docker compose -f docker-compose.prod.yml logs --since 24h backend | grep -c '"level": "ERROR"'
ls -lh backups | tail -5

# monthly
./scripts/restore.sh "$(ls backups/*.dump | tail -1)" --target-url "$SCRATCH_URL" && echo OK
```

Log fields available for alerting: `request_id`, `user_id`, `method`, `path`, `status`,
`duration_ms`, `environment`, `version`. Suggested alerts: `status>=500` rate > 1 %,
`duration_ms` p95 > 800 ms, any `REFRESH_REUSE_DETECTED`, `/api/ready` failing twice in a row.
