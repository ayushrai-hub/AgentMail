# Vercel Services deployment

Vercel Services is in Beta. This repository is prepared for one Vercel project with two services. Do not deploy the persistent worker as a Vercel Function.

## Services

Root [`vercel.json`](../vercel.json) defines:

| Service | Root | Framework | Entrypoint | Public rewrite |
| --- | --- | --- | --- | --- |
| `frontend` | `frontend/` | `nextjs` | Next.js App Router | yes |
| `backend` | `backend/` | `fastapi` | `app.main:app` | no |

The FastAPI application object is `app` in `backend/app/main.py`. `backend/pyproject.toml` also sets `[tool.vercel] entrypoint = "app.main:app"`. `backend/.python-version` pins Python 3.12, which Vercel supports.

The frontend service declares a private binding to the backend:

```json
{
  "type": "service",
  "service": "backend",
  "format": "url",
  "env": "BACKEND_INTERNAL_URL"
}
```

Vercel injects `BACKEND_INTERNAL_URL` at runtime. Do not set that variable yourself.

Public routing:

1. `/api` → frontend
2. `/api/*` → frontend
3. every other path → frontend

The backend has no public rewrite. Browser traffic cannot reach FastAPI directly. The Next.js handlers in `frontend/app/api/route.ts`, `frontend/app/api/[...path]/route.ts`, and `frontend/app/health/route.ts` call FastAPI through `BACKEND_INTERNAL_URL` and attach server-only `LAB_API_TOKEN`.

## Frontend API client

`frontend/lib/api.ts` calls same-origin paths such as `/api/overview`. It does not use `localhost:8010`, `NEXT_PUBLIC_API_URL`, or `NEXT_PUBLIC_LAB_API_TOKEN`.

Local `next dev` uses the same Next.js proxy. When `BACKEND_INTERNAL_URL` is absent, the proxy falls back to `LAB_API_URL`, then `NEXT_PUBLIC_API_URL`, then `http://127.0.0.1:8010`. That fallback is server-side only.

## Authentication

Backend middleware still requires `Authorization: Bearer <LAB_API_TOKEN>` when `LAB_API_TOKEN` is set. Do not put `LAB_API_TOKEN` or provider keys in any `NEXT_PUBLIC_` variable.

Set the same `LAB_API_TOKEN` on the frontend service and the backend service. The browser never receives it. The Next.js proxy adds `Authorization` on the server.

## Health and private endpoints

`GET /health` on the public URL is handled by the frontend health route, which proxies FastAPI `/health`. Backend `/health` remains unauthenticated. `/docs`, `/openapi.json`, and `/redoc` are not proxied and have no public backend rewrite.

## Environment variables

Set these on the Vercel project. Do not commit `.env` or `frontend/.env.local`. Do not set `BACKEND_INTERNAL_URL`; the binding injects it.

| Variable | Service | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | backend, worker | Hosted PostgreSQL URL |
| `AGENTMAIL_API_KEY` | backend, worker | AgentMail MCP/REST |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `NVIDIA_API_KEY` | backend, worker | Model providers |
| `NVIDIA_MODEL` | backend, worker | NIM model id |
| `LAB_API_TOKEN` | frontend and backend | Server-only lab bearer token |
| `FRONTEND_ORIGIN` | backend | Deployed dashboard origin, comma-separated if needed |
| `LAB_DRY_RUN` | backend, worker | Keep dry-run behavior explicit |
| `BACKEND_INTERNAL_URL` | frontend | Injected by the service binding. Do not set it manually. |

`NEXT_PUBLIC_API_URL` is not required for the production browser client.

## Hosted PostgreSQL

The local default is `postgresql+psycopg://localhost:5432/agentmail_lab`. That URL points at the developer Mac and will fail on Vercel.

Use hosted PostgreSQL. For Supabase on Vercel, prefer the **Transaction Pooler** URL (`*.pooler.supabase.com:6543`). `normalize_database_url()` converts `postgres://` and `postgresql://` to `postgresql+psycopg://` and adds `sslmode=require` for remote hosts when missing.

Serverless/Transaction Pooler connections use SQLAlchemy `NullPool` and psycopg `prepare_threshold=None`. See [SUPABASE_DEPLOYMENT_CHECK.md](SUPABASE_DEPLOYMENT_CHECK.md).

Apply migrations before serving traffic:

```bash
cd backend
DATABASE_URL='postgresql://USER:PASSWORD@HOST:6543/postgres?sslmode=require' alembic upgrade head
```

Use the provider connection string. Do not paste it into git, docs, or chat. API startup also calls `Base.metadata.create_all`, but production should still run Alembic.

The worker and the API must share the same database. The worker claims jobs with PostgreSQL `FOR UPDATE SKIP LOCKED`. Prefer a Session-mode or direct connection for the long-running worker if Transaction Pooler churn becomes a problem.

## Worker

`backend/app/worker/loop.py` is an infinite poll loop. It is not a request handler. Do not add it as a Vercel Function, cron, or Services HTTP entrypoint.

Deploy it as a separate long-running process that can stay up, restart after crashes, and receive `SIGTERM`. Options:

1. Run the existing `backend/Dockerfile` on a container host. Override the default API command with `python -m app.worker.loop`. The image comment already documents that override.
2. Run `python -m app.worker.loop` on a VM or other persistent Python host with the same environment variables as the API.
3. Vercel Daemons can run a Dockerfile worker in production, but they are a separate beta feature, they do not run on preview deployments, and this repository does not currently declare a daemon.

The API only enqueues `jobs` rows. Without a live worker, experiments stay `queued`.

## Build checks

```bash
cd frontend
npm run build

cd ../backend
pytest -q
```

These checks do not deploy the project.
