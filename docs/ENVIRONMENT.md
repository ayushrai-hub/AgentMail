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
| `DATABASE_URL` | Yes | SQLAlchemy URL, default `postgresql+psycopg://localhost:5432/agentmail_lab` |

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
| `NEXT_PUBLIC_API_URL` | `frontend/.env.local` | `http://localhost:8010` | Browser API base URL |
| `NEXT_PUBLIC_LAB_API_TOKEN` | `frontend/.env.local` | empty | Lab access token sent to the API. This is not an AgentMail or model provider secret. |

If the variable is missing, `frontend/lib/api.ts` falls back to `http://localhost:8000`. Local setup should keep `8010` because port `8000` is not this lab's API.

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
```

The dashboard reads this at build/dev time.

## Health check

`GET /health` reports whether AgentMail, OpenAI, and Anthropic keys are configured. It does not print key values.
