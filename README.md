# AgentMail Agent Reliability Lab

Evaluation and observability platform for autonomous email agents running on AgentMail.

The lab executes agents against versioned email scenarios, records MCP tool traces, scores deterministic reliability assertions, and exposes the results in a developer dashboard.

## What this is

An agent that can call an email API is not the same as an agent that completed the user's task. This platform measures recipient accuracy, thread integrity, context retention, duplicate sends, unauthorized actions, and recovery from tool failures.

## Architecture

See:

- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Vercel Services, hosted PostgreSQL, and worker hosting
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — frontend, backend, MCP, and data flow
- [docs/API.md](docs/API.md) — HTTP contracts
- [docs/SCHEMA.md](docs/SCHEMA.md) — database schema and migration review
- [docs/WORKER.md](docs/WORKER.md) — background worker
- [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) — environment variables
- [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) — dependency review
- [docs/AGENTMAIL_INTEGRATION.md](docs/AGENTMAIL_INTEGRATION.md) — AgentMail integration checklist evidence
- [docs/AGENT_RUNTIME.md](docs/AGENT_RUNTIME.md) — agent runtime checklist evidence
- [docs/BACKUP.md](docs/BACKUP.md) — backup, restore, and migration rollback
- [docs/RETENTION.md](docs/RETENTION.md) — sensitive email retention policy
- [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md) — latest persisted benchmark report

```
Next.js dashboard → FastAPI → PostgreSQL
                         ↓
                   background worker
                         ↓
        AgentMail hosted MCP + model provider + evaluator
```

Long-running experiments are queued as jobs. The API process does not execute scenarios.

## Requirements

- Python 3.12+
- Node.js 20+
- PostgreSQL 16
- AgentMail API key (`AGENTMAIL_API_KEY`)
- An OpenAI-compatible or Anthropic API key for live agent runs

## Setup

```bash
cp .env.example .env
# edit .env and set AGENTMAIL_API_KEY plus a working model key

python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./backend[dev]"

createdb agentmail_lab   # if needed
cd backend
alembic upgrade head
```

Start the API:

```bash
cd backend
uvicorn app.main:app --reload --port 8010
```

Start the worker in a second terminal:

```bash
cd backend
python -m app.worker.loop
```

Start the dashboard:

```bash
cd frontend
printf 'NEXT_PUBLIC_API_URL=http://localhost:8010\n' > .env.local
npm install
npm run dev
```

Open http://localhost:3000.

## Configuration

All secrets come from environment variables. Never commit `.env`. Full variable list: [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

| Variable | Purpose |
| --- | --- |
| `AGENTMAIL_API_KEY` | AgentMail REST and MCP auth (`x-api-key`) |
| `AGENTMAIL_MCP_URL` | Hosted MCP endpoint, default `https://mcp.agentmail.to/mcp` |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | Primary model provider |
| `ANTHROPIC_API_KEY` | Alternative model provider |
| `NVIDIA_API_KEY` / `NVIDIA_BASE_URL` / `NVIDIA_MODEL` | NVIDIA NIM OpenAI-compatible provider |
| `DATABASE_URL` | PostgreSQL SQLAlchemy URL |
| `LAB_DRY_RUN` | Record outbound actions without sending |
| `LAB_ALLOW_EXTERNAL_SEND` | Must remain false for automated evaluations |
| `LAB_API_TOKEN` | Optional lab API bearer token. When set, protected routes require `Authorization: Bearer <token>` |
| `NEXT_PUBLIC_API_URL` | FastAPI base URL used by the dashboard server proxy, default `http://localhost:8010` |
| `LAB_API_TOKEN` in `frontend/.env.local` | Server-only lab token. The dashboard proxy sends it to FastAPI. Do not expose it as `NEXT_PUBLIC_LAB_API_TOKEN`. |

## AgentMail constraints

- Use the hosted MCP server. This project does not ship a replacement MCP server.
- Discover tools live with `tools/list`. Do not hardcode a tool catalog as the runtime source of truth.
- Automated experiments send only between owned AgentMail inboxes.
- Unverified AgentMail organizations cannot send inbox-to-inbox. Verify the organization before live runs.
- Do not rotate API keys or create new organizations during experiments.
- MCP send tools do not document an idempotency key; duplicate prevention is evaluated from observed outbound messages.

## Reproducing the benchmark

1. Seed occurs automatically on API startup.
2. Dataset `email-agent-reliability` version `1.0.1` contains 32 scenarios. Import and export are available at `POST /api/datasets/import` and `GET /api/datasets/export`.
3. Create an experiment from the dashboard or `POST /api/experiments`.
4. The worker claims the job, provisions inboxes, runs the agent, evaluates, and persists traces.
5. Compare completed and failed experiments on the Benchmark Comparison page.

Reproducibility fields stored per experiment:

- dataset version
- agent configuration version
- prompt version
- model identifier
- evaluation version
- execution settings

Failed runs are preserved.

## Tests

```bash
cd backend
pytest -q

cd ../frontend
npm test
```

Live AgentMail tests run only when `AGENTMAIL_API_KEY` is set. They use inbox-to-inbox mail and never send to arbitrary external recipients.

## Health

`GET /health` checks database connectivity and reports whether credentials are configured. It does not print secrets.

## Deployment notes

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/SUPABASE_DEPLOYMENT_CHECK.md](docs/SUPABASE_DEPLOYMENT_CHECK.md). Vercel Services can host the Next.js dashboard and FastAPI API in one project. Public `/api` traffic stays on the Next.js proxy so `LAB_API_TOKEN` remains server-only. The backend is reached through a private service binding. The worker stays a separate long-running process. Point `DATABASE_URL` at hosted PostgreSQL (Supabase Transaction Pooler for serverless), not the local Mac database. Apply Alembic migrations before serving traffic.

## Current environment limitations

If `AGENTMAIL_API_KEY` or a valid model key is missing, live experiments fail as infrastructure failures and those failures are persisted. The dashboard never fabricates metrics.

Operator live checks against the hosted AgentMail MCP session are recorded in [docs/LIVE_VERIFICATION.md](docs/LIVE_VERIFICATION.md). Worker execution still authenticates with `AGENTMAIL_API_KEY`.
