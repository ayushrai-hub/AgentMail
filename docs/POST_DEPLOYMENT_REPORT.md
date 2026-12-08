# Post-deployment verification report

Date: 2026-12-08  
Production deployment: `dpl_379hPdqrfg2D46obU8wao47AY6yx`  
URL: https://agentmail-ruby.vercel.app  
Deployment alias: https://agentmail-fom0ia045-the-dream-protocol.vercel.app  
Git commit deployed: `aefa9437d6fb8c6cc9cc0287202ca1b0381adae9` (`main`)  
Commit message: Keep dashboard API auth on the server with a private FastAPI binding  
Build: Ready in ~1m; frontend Next.js 15.5.29 + backend FastAPI Python 3.12  

Do not treat the production deployment as healthy. Several critical runtime checks failed.

## Summary

Static dashboard pages render. Public `/api` and `/health` go through the Next.js frontend service and reach the private FastAPI backend over the service binding, but the backend Python process exits during lifespan startup while connecting to Postgres. Result: `FUNCTION_INVOCATION_FAILED` / HTTP 500.

Supabase schema is at Alembic head `8c4e1a92d6b1` and empty of application rows. AgentMail MCP works independently through the operator plugin. No worker is deployed.

## Verification matrix

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Frontend loads and dashboard pages render | **PASS** | `GET / /experiments /scenarios /configurations /traces /failures /benchmarks /settings` all returned HTTP 200 HTML with expected headings |
| 2 | `/health` returns 200 and confirms Supabase | **FAIL** | `GET https://agentmail-ruby.vercel.app/health` → `500 FUNCTION_INVOCATION_FAILED`. Runtime log: FastAPI/uvicorn `Application startup failed` during SQLAlchemy connection in lifespan |
| 3 | `/api/overview` through Next.js proxy | **FAIL** | `GET /api/overview` → `500 FUNCTION_INVOCATION_FAILED`. Request appears on both frontend host and `backend.*.services.vercel-infra.com` |
| 4 | FastAPI protected endpoints reject unauthenticated requests | **NOT TESTED** | Backend crashes before auth middleware can return `401`. Cannot prove `LAB_API_TOKEN` enforcement on the live deployment |
| 5 | `BACKEND_INTERNAL_URL` binding present and functional | **PARTIAL** | Binding routes traffic: logs show backend service host receiving `/health` and `/api/*` from the frontend. Backend still crashes, so end-to-end functional success is not proven |
| 6 | NVIDIA probe real completion | **NOT TESTED** | Depends on working `/api/integrations/nvidia/probe`. API paths currently 500 |
| 7 | Agent configurations create/save/retrieve | **FAIL** | `GET /api/agent-configurations` → 500. Supabase `agent_configurations` count = 0 |
| 8 | Scenarios load and experiments submit | **FAIL** | `GET /api/datasets`, `/api/experiments`, `/api/scenarios` path via dashboard APIs → 500. Supabase `scenarios=0`, `experiments=0` |
| 9 | Database records persist in Supabase | **PARTIAL** | Schema exists at `alembic_version=8c4e1a92d6b1` (20 tables). Application row counts are all 0 because the API never completed startup/seed |
| 10 | AgentMail MCP initialize/discover/safe read | **PASS** (operator path) | AgentMail MCP `list_inboxes` returned 3 owned lab inboxes. This is the Cursor plugin path, not the deployed worker/runtime MCP client |
| 11 | Traces and tool_invocations persist | **NOT TESTED** | Requires a successful agent/experiment run. Supabase `traces=0`, `tool_invocations=0` |
| 12 | No secrets in frontend bundles/logs/API responses | **PASS** (frontend HTML) | Dashboard HTML for all main pages contained no matches for `LAB_API_TOKEN`, provider keys, `am_us_`, `nvapi-`, or postgres URLs. API JSON bodies were not inspectable because endpoints 500 with platform error text only |
| 13 | Vercel build/runtime errors | **PARTIAL** | Build logs: no compile errors; deployment Ready. Runtime: repeated backend startup failures and `ImportError: cannot import name 'vc_handler' from 'vercel_runtime.vc_init'` after the process crashes |

## Root cause

Production runs commit `aefa943`, which includes the private FastAPI binding and Next.js proxy, but not the later Supabase Transaction Pooler engine hardening.

Runtime logs for `GET /health` and `GET /api/overview` show:

1. SQLAlchemy pool checkout during FastAPI lifespan startup fails.
2. uvicorn logs `Application startup failed. Exiting.`
3. The Python process exits with status 1 → Vercel returns `FUNCTION_INVOCATION_FAILED`.
4. A follow-on `ImportError: cannot import name 'vc_handler'...` appears after the crash.

Contributing factors on the deployed commit:

- No `NullPool` / `prepare_threshold=None` for Transaction Pooler / Vercel.
- No automatic remote `sslmode=require` normalization.
- Lifespan always runs `Base.metadata.create_all` + seed + backfill on cold start. DDL through a transaction pooler on every serverless invocation is unsafe and unnecessary once Alembic has migrated the schema.

## Fixes prepared (not on Production)

Branch target: `fix/post-deploy-supabase-runtime`

1. SQLAlchemy `NullPool` + psycopg `prepare_threshold=None` for Vercel/Transaction Pooler.
2. Remote `DATABASE_URL` gets `sslmode=require` when missing.
3. Serverless lifespan skips `create_all` and trace backfill; still idempotently seeds; catches startup DB errors so the ASGI app can stay up for `/health`.
4. Docs: `SUPABASE_DEPLOYMENT_CHECK.md`, deployment/env notes, this report.

Local verification of the fix branch:

- `pytest`: 81 passed, 2 skipped
- `frontend npm run build`: succeeded

## Commands used

```bash
vercel ls agentmail
vercel inspect dpl_379hPdqrfg2D46obU8wao47AY6yx --logs
vercel logs dpl_379hPdqrfg2D46obU8wao47AY6yx --since 1h --status-code 500
# HTTP probes against https://agentmail-ruby.vercel.app
# Supabase SQL counts via management API
# AgentMail MCP list_inboxes
```

## Remaining blockers

1. **Production backend remains down** until the fix branch is deployed to a Preview (then promoted intentionally). Do not assume Production is fixed.
2. **Confirm Vercel `DATABASE_URL` is the Supabase Transaction Pooler URL** (`*.pooler.supabase.com:6543`) with a working password and TLS. Encrypted env values cannot be inspected locally.
3. **Seed/data bootstrap** has not run against Supabase (`users/projects/scenarios/configs` are 0). After the API starts, lifespan seed should populate defaults.
4. **Worker is not deployed.** Experiments will stay `queued` until `python -m app.worker.loop` runs as a persistent process with the same database.
5. **Live MCP execution inside the deployed lab runtime is unproven.** Operator MCP `list_inboxes` passed; the backend worker MCP client path was not exercised end-to-end.
6. **NVIDIA probe unproven on Vercel.** Requires healthy API + `NVIDIA_API_KEY` + `NVIDIA_MODEL`.
7. **Auth enforcement unproven on Vercel** until the backend stays up long enough to return 401 without the proxy token.
8. **Supabase RLS is disabled** on public tables. Acceptable only while access is limited to the server DB password; enable RLS before any anon/authenticated client access.
9. **Secondary Vercel runtime `vc_handler` ImportError** appears after startup crash; re-check after the lifespan/DB fix lands on Preview.

## Pass/fail bottom line

Production deployment is **not verified**. Frontend shell: PASS. Backend API/health/data path: FAIL. MCP operator read: PASS. Worker/live experiment/traces/NVIDIA: NOT TESTED or FAIL.
