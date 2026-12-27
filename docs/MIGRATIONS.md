# TeamPulse — Database Migrations

TeamPulse uses **Alembic** with explicit, reviewed migrations. Autogenerate is a starting
point only: every migration is read, `server_default`s are added by hand, and both
directions are executed before it is committed.

---

## 1. Current chain

```
c15515d4c4ce  initial schema (v1.0)          → 15 tables
      │
e031c34bc765  github integration, sprints,   → +6 tables, 3 columns, 1 enum-ish default
              workload, refresh tokens,
              security audit (v1.1)  ◀── head
```

Verify at any time:

```bash
cd backend
PYTHONPATH=. ./.venv/bin/alembic current      # → e031c34bc765 (head)
PYTHONPATH=. ./.venv/bin/alembic history      # → the two revisions above
```

`GET /api/ready` compares the database revision with the Alembic head and reports a
mismatch as `503` with `checks.migrations`, so a container that starts against an
un-migrated database fails loudly instead of serving broken responses.

---

## 2. What `e031c34bc765` adds

### New tables (6)

| Table | Purpose | Notable constraints / indexes |
|---|---|---|
| `sprints` | time-boxed delivery | `ix_sprints_project_status`, `project_id` FK, `status` FK-free enum string |
| `github_connections` | one encrypted PAT per user | unique `user_id`, `token_fingerprint` index, org-scoped |
| `github_repositories` | repository ⇄ project association | `ix_github_repositories_org (organization_id, full_name)`, nullable `project_id` |
| `github_links` | commits / PRs linked to tasks | unique `(task_id, link_type, external_id)`, cached PR state/review/CI fields |
| `refresh_tokens` | rotating refresh tokens | unique `token_hash`, `family_id` index, `ix_refresh_tokens_user_active` |
| `security_events` | append-only audit trail | `ix_security_events_org_created`, `ix_security_events_type`, `request_id` index |
| `user_time_off` | availability windows | `ix_user_time_off_user_dates (user_id, start_date, end_date)` |

### Modified tables (3 columns)

| Table | Column | Notes |
|---|---|---|
| `tasks` | `sprint_id` | nullable FK → `sprints.id`, index; a task joins a sprint only through the sprint API |
| `tasks` | `sprint_position` | integer ordering inside the sprint, default 0 |
| `users` | `capacity_hours_per_week` | weekly capacity in hours, default `40` (server default) |

All new columns are **nullable or defaulted**, so the migration is backwards compatible:
an older application version keeps working against the migrated schema (it simply ignores
the new columns), which is what makes a rolling deploy safe.

---

## 3. Apply / roll back

```bash
cd backend

# apply everything
PYTHONPATH=. ./.venv/bin/alembic upgrade head

# step back one revision, then forward again (round-trip check)
PYTHONPATH=. ./.venv/bin/alembic downgrade -1
PYTHONPATH=. ./.venv/bin/alembic upgrade head

# show the SQL that would run
PYTHONPATH=. ./.venv/bin/alembic upgrade head --sql
```

In production the migration runs as a **one-shot container** before the API starts
(`docker-compose.prod.yml` service `migrate`), so the backend never races the schema.

---

## 4. Creating a new migration

```bash
cd backend
export DATABASE_URL=postgresql+psycopg://teampulse:teampulse@localhost:5432/teampulse

# 1. edit app/models/*.py
PYTHONPATH=. ./.venv/bin/alembic revision --autogenerate -m "add retro notes to sprints"

# 2. review the generated file:
#    - add server_default for every non-nullable column (autogenerate omits it)
#    - confirm index names follow ix_<table>_<column>
#    - make downgrade() actually reversible
# 3. round-trip it
PYTHONPATH=. ./.venv/bin/alembic upgrade head
PYTHONPATH=. ./.venv/bin/alembic downgrade -1
PYTHONPATH=. ./.venv/bin/alembic upgrade head

# 4. run the suite
./.venv/bin/pytest -q
```

House rules used in this repository:

1. **No destructive change without a data plan.** Dropping/renaming needs an explicit
   backfill step in the same migration.
2. **Non-nullable ⇒ `server_default`.** Existing rows must satisfy the constraint without
   an application round-trip.
3. **One logical change per revision**, message written in the imperative.
4. **`downgrade()` must work.** The restore drill depends on migrations being reversible.
5. **Never edit an applied migration** — add a new one.

---

## 5. Migration + backup interaction

The backup/restore tools (`scripts/backup.sh`, `scripts/restore.sh`) capture the schema
*and* the data, so a restore always lands on the revision recorded in
`alembic_version`. The procedures and expected timings are in
[`docs/OPERATIONS.md`](OPERATIONS.md).

Verified round trip (executed against the seeded database):

```
dump:   116 KB  (custom format, sha256 recorded)
restore → users=16 tasks=26 sprints=4 github_links=14 security_events=6
alembic_version = e031c34bc765
```
