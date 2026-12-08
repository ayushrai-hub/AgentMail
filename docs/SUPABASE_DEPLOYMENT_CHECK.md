# Supabase deployment check

Date: 2026-12-08  
Project: AgentMail Supabase (`gnkpuwfqtyhoctszhsjs`, region `ap-northeast-1`)  
Goal: prepare the Reliability Lab API for Supabase PostgreSQL over the Transaction Pooler without printing secrets or mutating local `.env` files.

## Findings

### Database configuration

- SQLAlchemy engine lives in `backend/app/db/session.py`.
- Settings load `DATABASE_URL` through Pydantic in `backend/app/config.py`.
- `normalize_database_url()` converts `postgres://` and `postgresql://` to `postgresql+psycopg://`.
- Remote hosts now get `sslmode=require` when missing.
- Supabase Transaction Pooler URLs (port `6543` / `*.pooler.supabase.com`) and Vercel/serverless runtimes now use:
  - `poolclass=NullPool`
  - `connect_args={"prepare_threshold": None}` for psycopg v3
  - `pool_pre_ping=True`
- Alembic online migrations reuse the same engine kwargs.
- Local Mac URLs keep the default SQLAlchemy pool.

### Alembic history

| Item | Result |
| --- | --- |
| Available heads | single head `8c4e1a92d6b1` |
| Chain | `base -> 0f0e215b5040 -> 8c4e1a92d6b1` |
| Duplicate migrations | none |
| New migration created | no |

### Pre-migration Supabase schema

- Public schema had **0** application tables.
- `alembic_version` did not exist.
- Supabase migration history was empty.

### Local secret access

- Vercel production env vars are marked **Encrypted/Sensitive**.
- `vercel env pull` and `vercel env run` expose empty values for those secrets locally.
- Local `.env` still points at `localhost:5432` and was not overwritten.
- Therefore `alembic upgrade head` could not be executed through the local CLI against Supabase.

### Migration execution path used

Because the encrypted Vercel `DATABASE_URL` is unavailable locally:

1. Generated equivalent SQL with `alembic upgrade head --sql` offline.
2. Applied that SQL to the AgentMail Supabase database through the Supabase management API.
3. Confirmed `alembic_version.version_num = 8c4e1a92d6b1`.
4. Confirmed `uq_inbox_mapping` is `UNIQUE (experiment_scenario_id, role, inbox_id)`.

No tables were dropped, truncated, or reset. No duplicate Alembic revision files were added.

## Commands used

```bash
# Inspect local URL shape without printing secrets
python scripts/classify_database_url.py

# Alembic heads / history
cd backend
alembic heads
alembic history

# Offline SQL for head
DATABASE_URL='postgresql+psycopg://user:pass@127.0.0.1:5432/postgres' \
  alembic upgrade head --sql

# Backend tests
env -u LAB_API_TOKEN ../.venv/bin/pytest -q
```

Supabase schema checks used the authenticated Supabase MCP (`list_tables`, `execute_sql`, `apply_migration`) against project `AgentMail`. Values from `DATABASE_URL`, passwords, API keys, and `LAB_API_TOKEN` were never printed.

## Migration results

| Check | Result |
| --- | --- |
| Connectivity via Supabase SQL API | PASS (`SELECT 1`) |
| Pending migrations before apply | PASS to detect: schema empty, needs `0f0e215b5040` then `8c4e1a92d6b1` |
| Apply schema to head | PASS via generated Alembic SQL |
| Current revision | PASS `8c4e1a92d6b1` |
| Expected tables present | PASS 20/20 including `alembic_version` |
| Inbox unique constraint at head | PASS |

Expected tables:

`alembic_version`, `users`, `projects`, `agent_configurations`, `scenario_datasets`, `scenarios`, `experiments`, `experiment_scenarios`, `jobs`, `agent_executions`, `traces`, `spans`, `tool_invocations`, `failure_categories`, `evaluation_results`, `evaluation_assertions`, `judge_evaluations`, `inbox_mappings`, `audit_logs`, `lab_settings`

## Verification steps

| Step | Result | Notes |
| --- | --- | --- |
| Inspect SQLAlchemy engine / config | PASS | NullPool + SSL + prepare_threshold for Transaction Pooler / Vercel |
| DATABASE_URL parsing + psycopg driver | PASS | `postgresql+psycopg` with remote `sslmode=require` |
| Connection pooling for serverless | PASS | NullPool when `VERCEL` or Transaction Pooler detected |
| Alembic config and heads | PASS | single head `8c4e1a92d6b1` |
| Existing schema compatibility | PASS | empty DB upgraded to head; no conflicts |
| Connectivity to Supabase | PASS | via Supabase SQL API |
| Local CLI `alembic upgrade head` against Supabase | FAIL | error category: `missing_or_unusable_database_url` because Encrypted Vercel secrets are empty locally |
| Schema matches migration head | PASS | revision and constraint verified |
| Expected tables exist | PASS | 20 tables |
| Backend tests | PASS | `80 passed, 2 skipped` |
| Local API `/health` database healthy | PASS | local process still uses Mac Postgres (`database: ok`) |
| API `/health` against Supabase | FAIL | cannot start local API with Encrypted Vercel `DATABASE_URL`; deployed `https://agentmail-ruby.vercel.app/health` returned `500 FUNCTION_INVOCATION_FAILED` |

## Remaining blockers

1. **Encrypted Vercel `DATABASE_URL` is not readable locally.** Local `alembic`/`uvicorn` cannot target Supabase until a non-sensitive local override is provided by the operator, or migrations are run in a trusted CI/deploy step that can read the secret.
2. **Deployed `/health` currently fails with `FUNCTION_INVOCATION_FAILED`.** The schema is ready, but the live Vercel Services deployment is not yet healthy. Investigate backend startup logs on Vercel; do not assume the database schema is the only cause.
3. **Confirm the Vercel `DATABASE_URL` is the Transaction Pooler URL** (`*.pooler.supabase.com:6543`) with `sslmode=require`. Sensitive values cannot be verified from this machine.
4. **Persistent worker should not share the Transaction Pooler long-term if connection churn becomes an issue.** Prefer Session mode or a direct/session connection for `python -m app.worker.loop`. The API serverless path should keep Transaction Pooler + NullPool.
5. **Supabase RLS is disabled on all public app tables.** The lab uses server-side SQLAlchemy with the database password, not the anon Data API, but the Supabase advisor flags this as critical if the anon/authenticated keys are exposed. Enable RLS and policies before any browser Supabase client access.
6. **Local `.env` still points at Mac Postgres.** That is intentional. Do not overwrite it with production credentials.

## Code changes made for this check

- `backend/app/config.py`: SSL normalization + Transaction Pooler detection
- `backend/app/db/session.py`: NullPool + `prepare_threshold=None` for pooler/serverless
- `backend/alembic/env.py`: reuse engine kwargs
- `backend/tests/unit/test_deploy_config.py`: pooling/SSL coverage
- `scripts/classify_database_url.py`: secret-safe URL classifier

## Sources

- [Using SQLAlchemy with Supabase](https://supabase.com/kb/troubleshooting/using-sqlalchemy-with-supabase-FUqebT)
- [Connect to your database](https://supabase.com/docs/guides/database/connecting-to-postgres)
- [Disabling prepared statements](https://supabase.com/kb/troubleshooting/disabling-prepared-statements-qL8lEL)
