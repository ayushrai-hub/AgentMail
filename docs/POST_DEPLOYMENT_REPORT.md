# Post-deployment verification report

Date: 2026-12-08  
Scope: AgentMail Reliability Lab on Vercel Services + Supabase

## Deployments inspected

| Role | Deployment | URL | Git commit | Notes |
| --- | --- | --- | --- | --- |
| Production | `dpl_379hPdqrfg2D46obU8wao47AY6yx` | https://agentmail-ruby.vercel.app | `aefa9437d6fb8c6cc9cc0287202ca1b0381adae9` (`main`) | Pre–pooler hardening; backend cold-start crash |
| Preview (pre-sanitize) | `dpl_os6ovqybsi8BnQJpkG3QQ4thDLq1` | https://agentmail-g1d69bygr-the-dream-protocol.vercel.app | `e9cbdfb760f4a0f0a9655c71ec55a0803c255a7b` | Lifespan alive; DNS fail on host `@@aws-0-…` |
| Preview (current) | `dpl_2MceLsGUVTMvpH3ZtKYWTHojKNEq` | https://agentmail-7ikgf9liy-the-dream-protocol.vercel.app | `d709f1b` (`fix/post-deploy-supabase-runtime`) | Host sanitizer + `/health` 503; DB auth still fails |

Probes used `vercel curl` because Preview has Vercel Deployment Protection (direct HTTP → 401).

## Summary

Frontend HTML shell renders on Production and Preview. Service binding routes `/health` and `/api/*` from the Next.js frontend to the private FastAPI backend. On Preview `d709f1b`, the backend process **stays up**, `/health` returns structured JSON, and the `@@` host paste bug is repaired in code—Postgres now reaches pooler IPs on port **6543**, then fails with `password authentication failed for user "postgres"`.

That username is wrong for Supabase Transaction Pooler (expected `postgres.<project_ref>`, e.g. `postgres.gnkpuwfqtyhoctszhsjs`). Fix the Vercel `DATABASE_URL` credentials/user; do not weaken auth in app code.

`NVIDIA_API_KEY` is **not** present in Vercel project env (only `NVIDIA_MODEL` / `NVIDIA_BASE_URL`). Worker is not deployed. Live in-process MCP is unproven; operator AgentMail MCP `list_inboxes` works.

## Verification matrix

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Frontend loads and dashboard pages render | **PASS** | Preview + Prod: `vercel curl` for `/ /experiments /scenarios /configurations /traces /failures /benchmarks /settings` → HTML 200, `len≈8–10k`, `<!DOCTYPE html>` |
| 2 | `/health` returns 200 and confirms Supabase | **FAIL** (improved signal) | Current Preview: `{"status":"degraded","database":"error",…,"agentmail_api_key_configured":true,"nvidia_model_configured":true,"nvidia_api_key_configured":false}` (not 200). Prior Preview: DNS `@@aws-0-…`. Prod: `FUNCTION_INVOCATION_FAILED` |
| 3 | `/api/overview` through Next.js proxy | **FAIL** | Current Preview still `Internal Server Error` after proxy→backend. Logs: pooler connect on `:6543` then `password authentication failed for user "postgres"` |
| 4 | FastAPI protected endpoints reject unauthenticated requests | **PARTIAL** | `LAB_API_TOKEN` is set in Vercel (Preview+Production). Middleware runs (`require_lab_token` in stack traces). Public internet cannot call the private backend without the Next proxy (which attaches the token). Direct 401 without token was **not** observed live; unit test `test_lab_token_is_enforced_when_configured` covers the behavior |
| 5 | `BACKEND_INTERNAL_URL` binding present and functional | **PASS** (routing) | Preview logs: every `/health` and `/api/*` hit appears on both frontend deployment host and `backend.4151687a….services.vercel-infra.com`. Non-DB route `POST /api/integrations/nvidia/probe` returned JSON through the proxy |
| 6 | NVIDIA probe real completion | **FAIL** | Preview `POST /api/integrations/nvidia/probe` → `{"ok":false,"configured":false,"reason":"NVIDIA_API_KEY is not set"}`. Vercel env list has `NVIDIA_MODEL` and `NVIDIA_BASE_URL` but **no** `NVIDIA_API_KEY` |
| 7 | Agent configurations create/save/retrieve | **FAIL** | `GET /api/agent-configurations` → 500. Supabase `agent_configurations` count = 0 |
| 8 | Scenarios load and experiments submit | **FAIL** | `GET /api/scenarios`, `/api/datasets` → 500. Supabase `scenarios=0`, `experiments=0` |
| 9 | Database records persist in Supabase | **PARTIAL** | Schema at Alembic head `8c4e1a92d6b1` via Supabase SQL. App tables empty (users/projects/scenarios/configs/experiments/traces/tool_invocations = 0). Persistence path not exercised because API cannot connect |
| 10 | AgentMail MCP initialize/discover/safe read | **PASS** (operator path) / **NOT TESTED** (runtime) | Cursor AgentMail MCP `list_inboxes` → 3 lab inboxes (`determinedgroup150@`, `zealousbuilding42@`, `yellowspace121@`). Deployed worker/runtime MCP client path not executed |
| 11 | Traces and tool_invocations persist | **NOT TESTED** | Requires successful agent/experiment run + worker. Supabase `traces=0`, `tool_invocations=0` |
| 12 | No secrets in frontend bundles/logs/API responses | **PASS** (sampled) | Preview HTML for `/` and `/settings` and NVIDIA probe JSON: no matches for `LAB_API_TOKEN`, `nvapi-`, `am_us_`, postgres URLs, `sk-…`, `Bearer …`. Runtime logs show hostnames only, not passwords. Full JS chunk inventory not exhaustively scanned |
| 13 | Vercel build/runtime errors | **PARTIAL** | Builds Ready. Preview runtime: repeated DB `OperationalError` on malformed host; lifespan logs `Startup database initialization failed` then continues. Prod: startup crash + prior `vc_handler` ImportError after exit. No frontend compile failures observed |

## Root cause (Preview)

1. **Earlier:** Connection string netloc contained extra `@` before the pooler hostname → DNS for `@@aws-0-ap-northeast-1.pooler.supabase.com`. Code now collapses `@@+` in the netloc.
2. **Current:** After sanitization, backend connects to Supabase pooler addresses on port 6543 but authenticates as user **`postgres`**, which fails. Transaction Pooler requires username `postgres.<project_ref>` and the matching database password.

## Fixes on `fix/post-deploy-supabase-runtime`

Already on Preview `e9cbdfb`:

1. `NullPool` + `prepare_threshold=None` for Vercel / Transaction Pooler  
2. Remote `sslmode=require` normalization  
3. Serverless lifespan skips `create_all` / backfill; catches startup DB errors so ASGI stays alive  

Added in this verification pass (commit after report):

4. `strip_spurious_database_host_at_signs` collapses `@@+` in `DATABASE_URL` netloc before engine create (repairs the live `@@aws-0-…` failure without printing secrets)  
5. `/health` returns HTTP **503** JSON `{status: degraded, database: error, …}` instead of an uncaught 500 when `SELECT 1` fails  
6. Classifier script flags `netloc_has_double_at` without dumping credentials  

Local verification: targeted + full `pytest` green after changes (see commit notes).

## Vercel env inventory (names only)

Present (Encrypted, Production + Preview): `DATABASE_URL`, `LAB_API_TOKEN`, `AGENTMAIL_API_KEY`, `NVIDIA_BASE_URL`, `NVIDIA_MODEL`, `LAB_DRY_RUN`  

**Missing:** `NVIDIA_API_KEY`  

Encrypted values are not pullable in plaintext locally; host malformation was confirmed from runtime logs only.

## Commands used

```bash
vercel ls
vercel logs dpl_os6ovqybsi8BnQJpkG3QQ4thDLq1 --since 1h --status-code 500 --expand
vercel curl /health --deployment agentmail-g1d69bygr-the-dream-protocol.vercel.app --yes
vercel curl /api/overview --deployment … --yes
vercel curl /api/integrations/nvidia/probe -X POST --data '{}' --deployment … --yes
vercel env ls
# Supabase MCP execute_sql for alembic_version + counts
# AgentMail MCP list_inboxes
```

## Remaining blockers

1. **Fix Vercel `DATABASE_URL`** to Transaction Pooler form: user `postgres.gnkpuwfqtyhoctszhsjs` (not bare `postgres`), correct password, host `aws-0-….pooler.supabase.com:6543`, TLS/`sslmode=require`, single `@` before host. Code can repair extra `@`; it cannot invent the right password/user.  
2. **Add `NVIDIA_API_KEY`** to Vercel (Preview/Production) if a real NVIDIA completion is required.  
3. **Worker not deployed.** Experiments stay `queued` until `python -m app.worker.loop` (or equivalent persistent process) runs against the same database.  
4. **Live MCP execution inside the lab runtime** (initialize → tools/list → safe read via worker/`AgentMailMcpClient`) is unproven; only the operator Cursor plugin path passed.  
5. **Do not auto-promote to Production.** Production still runs `aefa943` without the pooler/lifespan/`@@`/health fixes until an intentional promotion.  
6. **Seed/data bootstrap** has not run against Supabase (all app counts 0) until DB auth succeeds.  
7. **Auth 401** not proven on the live private binding from the public internet (by design); keep `LAB_API_TOKEN` set.  
8. **Supabase RLS** remains disabled on public tables; fine only while access is limited to the server DB password.  
9. **OpenMemory MCP** was unavailable this session (`namespaceStatus: error`); project guide updated in-repo only.

## Pass/fail bottom line

Production: **not verified** (backend crash on `aefa943`).  
Preview `d709f1b`: frontend **PASS**; binding **PASS**; `/health` structured degraded **PARTIAL**; DB connectivity **FAIL** (auth user `postgres` on pooler); NVIDIA real completion **FAIL** (missing key); configs/scenarios/experiments/traces **FAIL** / **NOT TESTED**; operator MCP read **PASS**; worker + runtime MCP **NOT TESTED**.  

Do not treat the deployment as production-ready until Preview `/health` returns 200 with `database: ok`, NVIDIA probe completes with a real model response (if required), and a worker processes at least one dry-run experiment with persisted traces.
