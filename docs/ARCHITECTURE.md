# AgentMail Agent Reliability Lab — Architecture

This document describes the implemented system. The repository started empty aside from `.gitignore` and Cursor/OpenMemory scaffolding. Existing working code was preserved while the lab was built.

## Phase 0 assessment

Runtime facts discovered during the original audit:

- Python 3.12 is available via `uv`/`python3.12`. Default `python3` is 3.15 and is avoided for dependency compatibility.
- Local PostgreSQL 16 is used. The Docker daemon was not reachable.
- `AGENTMAIL_API_KEY` was not present in process env or nearby project env files at first build.
- Hosted AgentMail MCP at `https://mcp.agentmail.to/mcp` returns HTTP 401 without credentials.
- Operator OAuth MCP verification later created two lab inboxes and completed inbox-to-inbox send/receive/reply. See [LIVE_VERIFICATION.md](LIVE_VERIFICATION.md).

## Documentation audit (verified sources)

- https://docs.agentmail.to/agent-onboarding
- https://www.agentmail.to/docs/llms.txt
- https://docs.agentmail.to/integrations/mcp
- Pinned MCP contract: `backend/contracts/mcp-manifest.json`
- AgentMail Python SDK and skills

Verified constraints that the implementation follows:

- REST auth: `Authorization: Bearer <am_...>`
- Backend MCP auth: `x-api-key`
- Interactive MCP clients may use OAuth
- Live `tools/list` is the runtime source of truth
- Reply uses `messageId`, not `threadId`
- List endpoints return previews; bodies come from `get_message` / `get_thread`
- Incoming mail is untrusted
- MCP send tools do not document an idempotency key
- Webhook CRUD is not in the MCP catalog; inbound wait polls list/get tools
- Automated experiments send only between owned inboxes
- Recipient inbox `threadId` differs from the sender inbox `threadId` for the same RFC message

## System topology

```
Browser
  Next.js dashboard :3000
        |
        |  HTTP JSON, NEXT_PUBLIC_API_URL
        v
FastAPI API :8010  ---- PostgreSQL agentmail_lab
        |
        |  POST /api/experiments inserts experiment + job
        v
Background worker  python -m app.worker.loop
        |
        +-- MCP client -> https://mcp.agentmail.to/mcp
        +-- Scenario harness (inbox-to-inbox)
        +-- Agent runtime (provider + MCP tools)
        +-- Safety gateway
        +-- Trace/span recorder + OpenTelemetry wrapper
        +-- Deterministic evaluator (+ optional judge)
```

The API never executes scenarios in a request handler. Creating an experiment writes `experiments`, `experiment_scenarios`, and a `jobs` row. The worker claims the job and performs the long-running work.

## Backend architecture

| Layer | Location | Responsibility |
| --- | --- | --- |
| HTTP API | `backend/app/main.py`, `backend/app/api/` | Health, CRUD, metrics, probe |
| Config | `backend/app/config.py` | Environment-backed settings |
| Persistence | `backend/app/db/`, `backend/app/models.py` | SQLAlchemy models and sessions |
| Migrations | `backend/alembic/` | Schema version `8c4e1a92d6b1` |
| Seed | `backend/app/seed.py` | Default user, project, configs, 32 scenarios |
| MCP | `backend/app/mcp/` | Streamable HTTP client and protocol parsing |
| AgentMail | `backend/app/agentmail/service.py` | Inbox, send, inbound wait, REST probe |
| Safety | `backend/app/safety/gateway.py` | Allowlist, dry-run, destructive-tool block, audit |
| Runtime | `backend/app/runtime/` | Provider abstraction, tool-calling loop, timeout, and transient retries |
| Scenarios | `backend/app/scenarios/dataset.py`, `backend/app/scenarios/io.py` | Versioned dataset `email-agent-reliability` `1.0.1` with import, export, and duplicate detection |
| Evaluation | `backend/app/evaluation/` | Assertions, scoring, classification, regression, judge |
| Observability | `backend/app/observability/` | Persisted traces/spans plus OpenTelemetry emission |
| Worker | `backend/app/worker/` | Job claim loop and experiment runner |

Request path:

1. Dashboard or client calls FastAPI.
2. API reads/writes PostgreSQL.
3. Experiment creation returns immediately with `queued`.
4. Worker later executes and persists traces, tool calls, evaluations, and summaries.
5. Dashboard reads those persisted records. Metrics are never hardcoded.

## Frontend architecture

The dashboard is a Next.js 15 App Router app. Pages are client components that fetch the FastAPI API with `cache: "no-store"`. There is no Next.js backend-for-frontend and no local mock API.

| Route | Page | API sources |
| --- | --- | --- |
| `/` | Overview | `GET /api/overview` |
| `/experiments` | Experiment list + create/queue | `GET /api/experiments`, configs, datasets, `POST /api/experiments` |
| `/experiments/[id]` | Experiment detail | `GET /api/experiments/{id}` |
| `/scenarios` | Scenario library + filter + import/export | `GET /api/scenarios`, `GET /api/datasets/export`, `POST /api/datasets/import` |
| `/configurations` | Agent configs + create | `GET/POST /api/agent-configurations` |
| `/traces` | Trace list + filters | `GET /api/traces` |
| `/traces/[id]` | Trace detail | `GET /api/traces/{id}` |
| `/failures` | Failure analysis | `GET /api/failures` |
| `/benchmarks` | Benchmark + regressions | `GET /api/benchmarks`, `GET /api/regressions` |
| `/settings` | Lab settings + MCP/NVIDIA probes | `GET/PUT /api/settings`, `POST /api/integrations/agentmail/probe`, `POST /api/integrations/nvidia/probe` |

Dashboard pages call same-origin `/api/...`. The Next.js routes `frontend/app/api/route.ts` and `frontend/app/api/[...path]/route.ts` proxy those requests to FastAPI and attach server-only `LAB_API_TOKEN`. Vercel Services keep the backend private: public `/api` traffic stays on the frontend, and the frontend calls FastAPI through the `BACKEND_INTERNAL_URL` binding. See [DEPLOYMENT.md](DEPLOYMENT.md).

Shared UI:

- `frontend/components/Shell.tsx` — sidebar navigation
- `frontend/components/Status.tsx` — pass/fail/status labels
- `frontend/lib/api.ts` — fetch helper and rate formatting
- `frontend/app/layout.tsx` — IBM Plex typography and shell

CORS on the API allows `http://localhost:3000`.

## MCP integration

1. Connect to `https://mcp.agentmail.to/mcp` over Streamable HTTP.
2. Authenticate with `x-api-key: $AGENTMAIL_API_KEY`.
3. `initialize` → store `mcp-session-id` → `notifications/initialized`.
4. Discover tools with `tools/list`.
5. Verify the credential with `list_inboxes`. Initialize and `tools/list` can succeed for some invalid keys.
6. Invoke tools with `tools/call`. Retry HTTP 429/5xx, timeouts, and transport errors.
7. Record request/response metadata without changing tool semantics.
8. Route outbound tools through the safety gateway.

The REST probe uses `GET /v0/inboxes` with a bearer token. Agent execution uses MCP tools.

## Related documents

- [API.md](API.md) — HTTP contracts
- [SCHEMA.md](SCHEMA.md) — database schema and migration review
- [WORKER.md](WORKER.md) — background worker
- [ENVIRONMENT.md](ENVIRONMENT.md) — environment configuration
- [DEPENDENCIES.md](DEPENDENCIES.md) — dependency review
- [LIVE_VERIFICATION.md](LIVE_VERIFICATION.md) — live MCP inbox verification

## Risks and unresolved questions

- Worker live runs still require `AGENTMAIL_API_KEY`. The Cursor OAuth MCP session is not reused as a backend secret.
- Model-backed agent runs require a working OpenAI-compatible or Anthropic key.
- Unverified AgentMail orgs cannot send inbox-to-inbox. That is classified as `infrastructure_failure`.
- Free-plan inbox caps require inbox reuse.
- `lab_settings.retention_days` is stored but no retention sweeper is implemented yet.
- Langfuse keys are accepted in config but the current observability path is persisted traces plus OpenTelemetry.
