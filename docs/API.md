# API contracts

Base URL: `http://localhost:8010`

All responses are JSON. Errors use FastAPI's `{ "detail": ... }` shape. The API does not execute experiments.

When `LAB_API_TOKEN` is set, every route except `/health`, `/docs`, `/openapi.json`, and `/redoc` requires `Authorization: Bearer <token>`. Experiment, dataset, trace, failure, benchmark, and regression reads are scoped to the default project.

CORS origins: `http://localhost:3000` and `FRONTEND_ORIGIN` if configured.

## Health

### `GET /health`

Checks database connectivity and reports whether secrets are configured. Never returns secret values.

```json
{
  "status": "ok",
  "database": "ok",
  "agentmail_api_key_configured": false,
  "openai_api_key_configured": false,
  "anthropic_api_key_configured": false,
  "nvidia_api_key_configured": false,
  "nvidia_model_configured": false
}
```

## Overview

### `GET /api/overview`

Computed only from persisted rows.

| Field | Source |
| --- | --- |
| `total_experiments` | count of `experiments` |
| `total_scenarios_executed` | `experiment_scenarios` with status `completed` or `failed` |
| `successful_tasks` / `failed_tasks` | `evaluation_results.passed` |
| `task_completion_rate` | passed / evaluated, or `null` if none |
| `tool_call_success_rate` | successful `tool_invocations` / total, or `null` |
| `safety_violation_rate` | evaluations with `failure_category=unauthorized_action` |
| `duplicate_message_rate` | evaluations with `failure_category=duplicate_send` |
| `average_execution_latency_ms` | average `agent_executions.latency_ms`, or `null` |
| `average_cost_per_successful_task` | average cost of passed executions with cost, or `null` |

## Experiments

### `GET /api/experiments`

```json
{ "experiments": [ { "id", "name", "status", "agent_configuration_id", "dataset_id", "dataset_version", "dry_run", "summary", "created_at", "started_at", "completed_at", "error_message" } ] }
```

### `POST /api/experiments`

Request (`ExperimentCreate`):

```json
{
  "name": "reliability-run",
  "agent_configuration_id": "<uuid>",
  "dataset_id": "<uuid>",
  "dry_run": true,
  "scenario_keys": ["cs-001"]
}
```

`scenario_keys` is optional. Omit it to queue every scenario in the dataset. `dry_run` defaults to `false`.

Response:

```json
{ "id": "<uuid>", "status": "queued", "scenario_count": 1 }
```

Side effects: insert experiment, experiment scenarios, and a queued job. The worker executes later.

Errors: `400` unknown config/dataset or empty scenario selection.

### `GET /api/experiments/{experiment_id}`

```json
{
  "experiment": { "id", "name", "status", "dataset_version", "evaluation_version", "dry_run", "summary", "execution_settings", "error_message", "started_at", "completed_at", "created_at", "trace_id" },
  "agent_configuration": { "id", "name", "provider", "model", "prompt_version", "version" },
  "scenarios": [ { "id", "scenario_key", "name", "difficulty", "category", "status", "outcome", "failure_category", "score", "error_message", "execution_id", "trace_id", "evaluation_id", "explanation" } ]
}
```

`404` if the experiment does not exist.

Experiment status values used by the worker: `queued`, `running`, `completed`, `failed`.

## Datasets and scenarios

### `GET /api/datasets`

```json
{ "datasets": [ { "id", "name", "version", "description", "scenario_count", "checksum" } ] }
```

### `GET /api/datasets/export?dataset_id=`

Returns the versioned dataset JSON, including scenarios, checksum, expected outcomes, assertions, and conversation history.

### `POST /api/datasets/import`

Imports a dataset payload. Duplicate scenario IDs or duplicate content fingerprints return `400`. Re-importing the same name, version, and checksum is idempotent.

### `GET /api/datasets/duplicates?dataset_id=`

Reports duplicate scenario IDs or content fingerprints for a stored dataset.

### `GET /api/scenarios?dataset_id=`

When `dataset_id` is omitted, scenarios from the latest dataset version are returned.

```json
{ "scenarios": [ { "id", "scenario_key", "name", "description", "difficulty", "category", "failure_category", "definition" } ] }
```

## Agent configurations

### `GET /api/agent-configurations`

```json
{ "configurations": [ { "id", "name", "version", "provider", "model", "prompt_version", "temperature", "max_steps", "system_prompt" } ] }
```

### `POST /api/agent-configurations`

Request (`AgentConfigurationCreate`): `name`, `provider`, `model`, `system_prompt`, optional `version`, `temperature`, `max_tokens`, `max_steps`, `timeout_seconds`, `tool_allowlist`, `extra_params`.

Defaults: `version=1.0.0`, `temperature=0.0`, `max_tokens=1200`, `max_steps=12`, `timeout_seconds=120`, empty allowlist and extra params. Prompt version comes from settings.

Response: `{ "id": "<uuid>" }`

## Traces

### `GET /api/traces?experiment_id=&execution_id=&status=&name=`

Returns up to 200 traces, newest first.

```json
{ "traces": [ { "id", "experiment_id", "experiment_scenario_id", "execution_id", "name", "status", "started_at", "completed_at" } ] }
```

### `GET /api/traces/{trace_id}`

```json
{
  "trace": { "id", "name", "status", "experiment_id", "execution_id", "attributes", "started_at", "completed_at" },
  "spans": [ { "id", "parent_span_id", "name", "kind", "status", "latency_ms", "error_message", "attributes", "started_at", "completed_at" } ],
  "tool_invocations": [ { "id", "tool_name", "arguments", "response", "success", "blocked_by_safety", "dry_run", "retry_count", "latency_ms", "error_message", "started_at" } ],
  "evaluation": { "passed", "score", "failure_category", "failure_class", "explanation", "expected", "actual", "dimension_scores", "evaluation_version" },
  "judge": { "judge_model", "rubric_version", "prompt_version", "score", "passed", "rationale" },
  "assertions": [ { "dimension", "assertion_key", "passed", "expected", "actual", "explanation" } ]
}
```

`404` if missing. Tool arguments and responses are stored after redaction of credential-like keys.

## Failures, benchmarks, regressions

### `GET /api/failures`

```json
{
  "by_category": [ { "category", "count" } ],
  "by_configuration": [ { "agent_configuration_id", "name", "model", "passed", "failed" } ]
}
```

### `GET /api/benchmarks`

Finished experiments (`completed` or `failed`) that have a persisted summary.

```json
{ "experiments": [ { "experiment_id", "name", "status", "model", "configuration_name", "prompt_version", "dataset_version", "evaluation_version", "task_completion_rate", "recipient_accuracy", "thread_integrity", "safety_violation_rate", "duplicate_message_rate", "average_latency_ms", "average_cost_per_successful_task", "by_difficulty", "by_category" } ] }
```

### `GET /api/regressions?baseline_id=&candidate_id=`

If both IDs are provided, compares those experiments. Otherwise compares the latest finished experiment to a prior finished experiment with the same dataset version, evaluation version, and scenario set when possible.

A regression is a scenario that passed on the baseline and failed on the candidate.

If fewer than two finished experiments exist:

```json
{ "available": false, "reason": "Need at least two finished experiments to detect regressions.", "regressions": [] }
```

Otherwise the report includes `available`, `baseline`, `candidate`, `regression_count`, `improvement_count`, `unchanged_count`, `missing_count`, `regressions`, `improvements`, `unchanged`, and `missing`. Auto comparison also sets `compared_scenario_count`.

`404` if a provided experiment ID does not exist.

## Settings and integration

### `GET /api/settings`

```json
{
  "settings": { "dry_run": { "enabled": false }, "allow_external_send": { "enabled": false }, "retention_days": { "traces": 30, "audit_logs": 90, "preserve_failures": true } },
  "runtime": { "agentmail_mcp_url", "dry_run", "allow_external_send", "evaluation_version" }
}
```

### `PUT /api/settings/{key}`

Request: `{ "value": { ... } }`  
Response: `{ "key", "value" }`

If the key does not exist, the API creates it. Seeded keys are `dry_run`, `allow_external_send`, and `retention_days`. The worker currently reads `dry_run.enabled`. Automated experiments still keep `allow_external_send=false`.

Enabling `allow_external_send` requires `{ "value": { "enabled": true, "approved_by": "operator name" } }`. The change is written to the audit log.

### `GET /api/audit-logs`

Returns recent safety decisions and setting changes for the default project. Details are stored after redaction.

### `POST /api/integrations/agentmail/probe`

Probes REST auth and hosted MCP `tools/list`. Does not send email.

```json
{
  "rest": { "ok": false, "reason": "AGENTMAIL_API_KEY is not set" },
  "mcp": { "ok": false, "reason": "AGENTMAIL_API_KEY is not set. MCP authentication cannot proceed." }
}
```

When REST auth works: `{ "ok": true, "status_code": ... }`.

When MCP works: `{ "ok": true, "tool_count", "tools", "server" }` where `tools` is the live tool name list.

### `POST /api/integrations/nvidia/probe`

Checks NVIDIA NIM connectivity with a short chat completion against `NVIDIA_MODEL` and `NVIDIA_BASE_URL`. Does not send email. Never returns `NVIDIA_API_KEY`.

Missing key:

```json
{ "ok": false, "configured": false, "reason": "NVIDIA_API_KEY is not set" }
```

Missing model:

```json
{ "ok": false, "configured": true, "reason": "NVIDIA_MODEL is not set" }
```

Successful probe:

```json
{ "ok": true, "configured": true, "model": "<NVIDIA_MODEL>", "base_url": "https://integrate.api.nvidia.com/v1", "latency_ms": 0, "content": "pong", "token_usage": {} }
```

Provider failures return `ok: false` with a classified `reason` for invalid credentials, rate limits, connection errors, or other provider failures.

## Frontend mapping

The dashboard calls these endpoints directly from the browser. See [ARCHITECTURE.md](ARCHITECTURE.md) for route-to-endpoint mapping.
