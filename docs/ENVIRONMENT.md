# Environment configuration

Copy the template and edit local secrets. Never commit `.env` or `frontend/.env.local`.

```bash
cp .env.example .env
```

The backend loads `.env` and `../.env` through Pydantic Settings. Process environment variables override file values.

## Required for live worker runs

| Variable | Required | Purpose |
| --- | --- | --- |
| `AGENTMAIL_API_KEY` | Yes for worker MCP/REST | AgentMail auth. MCP uses `x-api-key`. REST uses `Authorization: Bearer`. |
| `OPENAI_API_KEY` | Yes if provider is `openai` | OpenAI-compatible model calls |
| `ANTHROPIC_API_KEY` | Yes if provider is `anthropic` | Anthropic model calls |
| `NVIDIA_API_KEY` | Yes if provider is `nvidia` | NVIDIA NIM auth. Read only from the environment. |
| `NVIDIA_MODEL` | Yes if provider is `nvidia` | NIM model id used by the probe and as the default when a config omits a model |
| `DATABASE_URL` | Yes | SQLAlchemy URL. Local default is `postgresql+psycopg://localhost:5432/agentmail_lab`. Hosted deployments must use the provider URL with TLS. For Supabase on Vercel use the Transaction Pooler URL; see [DEPLOYMENT.md](DEPLOYMENT.md) and [SUPABASE_DEPLOYMENT_CHECK.md](SUPABASE_DEPLOYMENT_CHECK.md). |

## AgentMail

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTMAIL_MCP_URL` | `https://mcp.agentmail.to/mcp` | Hosted MCP endpoint |
| `AGENTMAIL_API_URL` | `https://api.agentmail.to` | REST base URL for the auth probe |

## Models

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible base URL |
| `OPENAI_MODEL_PRIMARY` | `gpt-4.1-mini` | Seeded primary configuration model |
| `OPENAI_MODEL_ALT` | `gpt-4.1` | Seeded alternative configuration model |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Anthropic base URL |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-5` | Default Anthropic model name |
| `NVIDIA_BASE_URL` | `https://integrate.api.nvidia.com/v1` | NVIDIA NIM OpenAI-compatible base URL |
| `NVIDIA_MODEL` | empty | Configurable NIM model id. Do not hardcode a model in application code. |

## Judge

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENABLE_LLM_JUDGE` | `false` | Optional advisory judge |
| `JUDGE_PROVIDER` | `openai` | Judge provider |
| `JUDGE_MODEL` | `gpt-4.1-mini` | Judge model |

The judge is never the sole source of truth for objective outcomes.

## Lab safety and runtime

| Variable | Default | Purpose |
| --- | --- | --- |
| `LAB_API_TOKEN` | empty | When set, API routes except `/health` require `Authorization: Bearer <token>` |
| `LAB_DRY_RUN` | `false` | Process-level dry-run |
| `LAB_ALLOW_EXTERNAL_SEND` | `false` | Must stay false for automated evaluations |
| `LAB_MAX_AGENT_STEPS` | `12` | Seeded agent step budget |
| `LAB_AGENT_TIMEOUT_SECONDS` | `120` | Seeded agent timeout |
| `LAB_INBOUND_WAIT_SECONDS` | `45` | Harness inbound poll timeout |

Dashboard settings can also persist `dry_run` and `allow_external_send` in `lab_settings`. The worker still forces `allow_external_send=false` for automated experiments.

## Observability

| Variable | Default | Purpose |
| --- | --- | --- |
| `OTEL_SERVICE_NAME` | `agentmail-reliability-lab` | OpenTelemetry service name |
| `LANGFUSE_PUBLIC_KEY` | empty | Reserved; not required by the current tracer |
| `LANGFUSE_SECRET_KEY` | empty | Reserved; redacted from logs if present |
| `LANGFUSE_HOST` | empty | Reserved |

Traces used by the dashboard are persisted in PostgreSQL. OpenTelemetry spans are emitted locally; console export is off unless `ENVIRONMENT=otel-console`.

## Frontend

| Variable | File | Default | Purpose |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `frontend/.env.local` | `http://localhost:8010` | Server-side proxy target for dashboard API calls |
| `LAB_API_URL` | `frontend/.env.local` | `NEXT_PUBLIC_API_URL` or `http://127.0.0.1:8010` | Optional server-only FastAPI base URL used by the dashboard proxy |
| `LAB_API_TOKEN` | `frontend/.env.local` | empty | Server-only copy of the lab API token. The Next.js `/api/*` proxy adds `Authorization: Bearer`. Never put this value in a `NEXT_PUBLIC_` variable. |

The browser calls same-origin `/api/...`. `frontend/lib/api.ts` does not send `LAB_API_TOKEN`. The proxy reads the token on the Next.js server and forwards it to FastAPI. On Vercel, set `LAB_API_TOKEN` on both the frontend and backend services. `BACKEND_INTERNAL_URL` is injected by the private service binding and should not be set manually.

## Additional settings supported by `backend/app/config.py`

These have defaults and can be set as environment variables even if they are not listed in `.env.example`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `AgentMail Agent Reliability Lab` | FastAPI title |
| `ENVIRONMENT` | `development` | If set to `otel-console`, OpenTelemetry prints spans |
| `API_HOST` | `0.0.0.0` | Documented bind host |
| `API_PORT` | `8010` | Documented API port |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | Extra CORS origin |
| `EVALUATION_VERSION` | `1.0.0` | Stored on new experiments |
| `PROMPT_VERSION` | `1.0.0` | Stored on new agent configurations |

## Frontend env file

Create `frontend/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8010
LAB_API_TOKEN=
```

Set `LAB_API_TOKEN` to the same value as the API process when lab auth is enabled. Keep it server-only. Restart the dashboard after changing this file.

## Health check

`GET /health` reports whether AgentMail, OpenAI, Anthropic, and NVIDIA keys are configured. It also reports whether `NVIDIA_MODEL` is set. It does not print key values.

NVIDIA NIM setup:

1. Create a key at [NVIDIA API](https://build.nvidia.com/).
2. Put `NVIDIA_API_KEY` and a catalog `NVIDIA_MODEL` in `.env`. Leave `NVIDIA_BASE_URL` at `https://integrate.api.nvidia.com/v1` unless you run a private NIM.
3. Restart the API and worker so they reload `.env`.
4. Create an agent configuration with provider `nvidia` and the same model id.
5. Call `POST /api/integrations/nvidia/probe` to verify connectivity and a short model response. The probe returns `ok: false` when the key or model is missing. It never returns the API key.
