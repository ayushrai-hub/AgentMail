# Dependency review

Reviewed against actual imports in `backend/app`, `backend/tests`, and `frontend/app`.

## Backend (`backend/pyproject.toml`)

| Package | Used by | Verdict |
| --- | --- | --- |
| `fastapi` | API app and routes | Keep |
| `uvicorn[standard]` | API server | Keep |
| `sqlalchemy` | ORM, metrics, worker | Keep |
| `alembic` | Migrations | Keep |
| `psycopg[binary]` | PostgreSQL driver | Keep |
| `pydantic` | Request schemas | Keep |
| `pydantic-settings` | Environment config | Keep |
| `httpx` | MCP client and REST probe | Keep |
| `python-dotenv` | `.env` loading via Pydantic Settings | Keep |
| `openai` | OpenAI-compatible provider | Keep |
| `anthropic` | Anthropic provider | Keep |
| `opentelemetry-api` / `opentelemetry-sdk` | Trace emission wrapper | Keep |
| `agentmail` | Official AgentMail SDK, declared for the required stack | Keep; current REST probe uses `httpx` rather than the SDK client |
| `pytest`, `pytest-asyncio` | Test suite | Keep as `dev` extras |
| `httpx` in `dev` | Available to tests | Keep |

Removed:

- `python-dateutil` — no application or test imports. Datetime handling uses the standard library.

Not added:

- No Langfuse SDK. Config accepts Langfuse variables, but observability is PostgreSQL traces plus OpenTelemetry.
- No Celery/RQ. The worker is a small PostgreSQL job loop, which matches the current scale.

## Frontend (`frontend/package.json`)

| Package | Used by | Verdict |
| --- | --- | --- |
| `next`, `react`, `react-dom` | App Router dashboard | Keep |
| `recharts` | Failure analysis chart | Keep |
| `typescript`, `@types/*` | Typecheck | Keep |
| `tailwindcss`, `postcss`, `autoprefixer` | Styling | Keep. Direct `postcss` is `^8.5.23`, with an npm override so Next 15.5.29 uses the same patched PostCSS instead of the nested `8.4.31` advisory. Next was not upgraded to 16. |

Not added:

- No shadcn/ui package set. The dashboard uses a small custom shell, tables, and Tailwind tokens.
- No client state library. Pages fetch on mount.

## Review result

The remaining packages map to implemented features. No unused runtime dependency remains after removing `python-dateutil`.
