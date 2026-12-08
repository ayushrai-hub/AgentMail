# OpenMemory Guide

Living index for AgentMail Agent Reliability Lab.

## Overview

Evaluation and observability platform for autonomous email agents on AgentMail. Developers run versioned scenarios, persist MCP tool traces, score deterministic reliability assertions, and inspect failures in a Next.js dashboard.

## Architecture

- FastAPI API on port 8010
- Background worker with PostgreSQL `FOR UPDATE SKIP LOCKED`
- PostgreSQL database `agentmail_lab`
- Next.js dashboard on port 3000
- Hosted AgentMail MCP at `https://mcp.agentmail.to/mcp`
- Backend MCP auth uses `x-api-key` from `AGENTMAIL_API_KEY`
- Cursor AgentMail plugin can authenticate with OAuth for live operator checks

## User Defined Namespaces

- [Leave blank - user populates]

## Components

- MCP client: `backend/app/mcp/client.py`
- AgentMail integration: `backend/app/agentmail/service.py`
- Safety gateway: `backend/app/safety/gateway.py`
- Agent runtime: `backend/app/runtime/`
- Evaluation engine: `backend/app/evaluation/`
- Scenario import/export/validation: `backend/app/scenarios/io.py`
- Regression detection: `backend/app/evaluation/regression.py`
- Trace recorder + OpenTelemetry wrapper: `backend/app/observability/`
- Worker: `backend/app/worker/`
- Dashboard: `frontend/app/`

## Documentation

- Architecture: `docs/ARCHITECTURE.md`
- API contracts: `docs/API.md`
- Schema/migrations: `docs/SCHEMA.md`
- Worker: `docs/WORKER.md`
- Environment: `docs/ENVIRONMENT.md`
- Deployment: `docs/DEPLOYMENT.md`
- Supabase check: `docs/SUPABASE_DEPLOYMENT_CHECK.md`
- Post-deploy verification: `docs/POST_DEPLOYMENT_REPORT.md`
- Dependencies: `docs/DEPENDENCIES.md`
- AgentMail integration: `docs/AGENTMAIL_INTEGRATION.md`
- Agent runtime: `docs/AGENT_RUNTIME.md`

## Patterns

- Live MCP `tools/list` is runtime source of truth; `backend/contracts/mcp-manifest.json` is a pinned snapshot
- Automated experiments send only between owned inboxes
- Recipient inbox `threadId` is the evaluation thread, not the sender inbox `threadId`
- Infrastructure failures are persisted with inspectable traces
- LLM judge is optional and never the sole source of truth
- Dashboard metrics come only from persisted records
- MCP `initialize`/`tools/list` are not sufficient proof of auth; `list_inboxes` is the credential probe
- Invalid REST bearer tokens currently return HTTP 403 rather than 401
- Lab inbound handling is polling; webhooks are not implemented
- Agent execution timeout uses `agent_configurations.timeout_seconds`
- Runtime retries transient tool failures and never retries safety blocks
- Empty process env values can mask `.env`; load with override when starting API/worker
- Live LLM agent runs still require a model API key
- Dataset version `1.0.1` is the current seeded reliability dataset
- LLM judge runs only for semantic response-quality scenarios when enabled
- Tool arguments and responses are persisted after redaction
- Trace list filters by experiment, execution, status, and name
- API lists and metrics are scoped to the default project
- LAB_API_TOKEN, when set, protects API routes except health
- Dashboard browser calls same-origin `/api/*`; Next.js proxies to FastAPI and attaches `LAB_API_TOKEN` on the server. Do not put the lab token in `NEXT_PUBLIC_` variables. On Vercel the backend has no public rewrite; the frontend calls it through `BACKEND_INTERNAL_URL`
- From `backend/`, Pydantic loads `backend/.env` then root `.env`; an empty later value such as `NVIDIA_MODEL=` overrides a set earlier value
- Vercel `DATABASE_URL` must not contain extra `@` before the pooler host; `normalize_database_url` collapses `@@+` in the netloc because SQLAlchemy/psycopg otherwise resolve hosts like `@@aws-0-….pooler.supabase.com`
- Serverless FastAPI lifespan skips `create_all`/backfill, catches startup DB errors, and `/health` returns 503 `{database: error}` when Postgres is unreachable
- Vercel Preview verification requires `vercel curl` when Deployment Protection is on; `NVIDIA_API_KEY` must be set separately from `NVIDIA_MODEL`
- Local run: Postgres `agentmail_lab` on `:5432`, API `:8010`, Next `:3000`, worker via `python -m app.worker.loop` (tmux sessions `agentmail-api` / `agentmail-web` / `agentmail-worker` are convenient)
- Empty `NVIDIA_MODEL=` in root `.env` overrides a nonempty `backend/.env`; Settings strip whitespace on key fields. Keep `LAB_API_TOKEN` identical in root `.env` and `frontend/.env.local`
- Corrupt Next `.next` (`Cannot find module './887.js'`) → delete `frontend/.next` and restart `npm run dev`
- External send enablement requires approved_by human approval
- Backup/restore scripts live in scripts/ and docs/BACKUP.md
- Sensitive email retention policy is documented in docs/RETENTION.md
- Dashboard pages expose loading, empty, and error states from persisted API data
- Inbox mappings are unique per scenario so free-plan inbox reuse can persist across a 32-scenario experiment
- Worker startup requeues stale running jobs after a crash
- Next 15.5.29 PostCSS advisories are mitigated with a patched PostCSS override; Next 16 was not applied
- Live AgentMail send tests skip when the free-plan daily send limit returns HTTP 429
- NVIDIA NIM is an OpenAI-compatible provider selected as `nvidia`; key and model come from `NVIDIA_API_KEY` and `NVIDIA_MODEL`
- Vercel Services config lives in root `vercel.json`: frontend Next.js binds privately to FastAPI `app.main:app`; public `/api` and `/health` stay on the frontend proxy; `BACKEND_INTERNAL_URL` is injected by the binding
- The worker loop is a persistent process and is not a Vercel Function; hosted `DATABASE_URL` must not use the local Mac Postgres default
- Supabase Transaction Pooler uses SQLAlchemy NullPool, remote `sslmode=require`, and psycopg `prepare_threshold=None`; AgentMail Supabase schema is at Alembic head `8c4e1a92d6b1`
- Encrypted Vercel env vars cannot be pulled locally; local `.env` stays on localhost Postgres
- Production deploy `aefa943` frontend pages PASS but backend lifespan crashes on DB connect (`FUNCTION_INVOCATION_FAILED`); fix branch adds NullPool/SSL and serverless-safe lifespan
