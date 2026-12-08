# Database schema and migrations

## Current state

- Engine: PostgreSQL 16
- ORM: SQLAlchemy 2 models in `backend/app/models.py`
- Migrations: Alembic
- Head revision: `8c4e1a92d6b1` (`allow reused inboxes to map per scenario`)
- Previous revision: `0f0e215b5040` (`initial reliability lab schema`)
- Live local database `agentmail_lab` is at the current head
- Hosted Supabase AgentMail project was migrated to the same head on 2026-12-08; see [SUPABASE_DEPLOYMENT_CHECK.md](SUPABASE_DEPLOYMENT_CHECK.md)
- Application tables: 19, plus Alembic’s `alembic_version`
- JSON columns use `JSON` with a PostgreSQL `JSONB` variant

Apply with:

```bash
cd backend
alembic upgrade head
```

`alembic/env.py` loads `DATABASE_URL` from settings. API startup also calls `Base.metadata.create_all` as a safety net; production should still run Alembic.

## Review findings

- Required tables from the product spec are present.
- Extra tables: `jobs`, `judge_evaluations`, `lab_settings`.
- Foreign keys exist for experiment isolation and trace/evaluation linkage.
- Frequently queried fields are indexed: status, experiment IDs, failure category/class, tool name, inbox ID, scenario key/category/difficulty.
- Every table has `created_at` and `updated_at`.
- Secrets are not stored in ordinary columns. Inbox mappings store addresses and IDs only.
- Dataset versioning is `scenario_datasets(project_id, name, version)` plus checksum.
- Reproducibility fields live on `experiments`: dataset version, evaluation version, execution settings, agent configuration.
- Failed runs are preserved; there is no delete-on-fail path.
- Retention days are stored in `lab_settings` but no cleanup job is implemented yet.

## Tables

### Identity and project

| Table | Purpose | Keys / indexes |
| --- | --- | --- |
| `users` | Lab operator | unique `email` |
| `projects` | Isolation boundary | FK `owner_id`, unique `slug` |

### Configuration and datasets

| Table | Purpose | Keys / indexes |
| --- | --- | --- |
| `agent_configurations` | Versioned model/prompt configs | unique `(project_id, name, version)` |
| `scenario_datasets` | Versioned scenario sets | unique `(project_id, name, version)`, checksum |
| `scenarios` | One scenario definition JSON | unique `(dataset_id, scenario_key)` |

### Experiment execution

| Table | Purpose | Keys / indexes |
| --- | --- | --- |
| `experiments` | One queued/run benchmark | status, project, dataset/eval versions, summary |
| `experiment_scenarios` | Per-scenario outcome | unique `(experiment_id, scenario_id)` |
| `jobs` | Persistent worker queue | status, locked_by, attempts |
| `agent_executions` | Agent run for one scenario | failure_class, latency, token_usage, cost, evidence |
| `inbox_mappings` | Owned inbox assignment | unique `(experiment_scenario_id, role, inbox_id)` so reused owned inboxes can be recorded for every scenario |

### Observability and evaluation

| Table | Purpose | Keys / indexes |
| --- | --- | --- |
| `traces` | Experiment or execution trace | experiment/scenario/execution FKs |
| `spans` | Parent-child execution spans | `(trace_id, started_at)` |
| `tool_invocations` | MCP tool evidence | execution, tool_name |
| `evaluation_results` | Scenario score | passed, failure_category, failure_class |
| `evaluation_assertions` | Explainable checks | dimension |
| `judge_evaluations` | Optional advisory judge | judge model, rubric, prompt version |
| `failure_categories` | Classification catalog | unique `key` |
| `audit_logs` | Outbound/safety decisions | action, experiment |
| `lab_settings` | Mutable lab flags | unique `key` |

## Relationships

```
users 1─* projects
projects 1─* agent_configurations
projects 1─* scenario_datasets 1─* scenarios
projects 1─* experiments
experiments 1─* experiment_scenarios *─1 scenarios
experiments 1─* jobs
experiment_scenarios 1─* agent_executions
agent_executions 1─* tool_invocations
experiments 1─* traces 1─* spans
agent_executions 1─* traces
experiment_scenarios 1─* evaluation_results 1─* evaluation_assertions
evaluation_results 1─* judge_evaluations
experiments 1─* inbox_mappings
experiments 1─* audit_logs
```

## Status fields

- Experiment: `queued`, `running`, `completed`, `failed`
- Experiment scenario: `queued`, `running`, `completed`, `failed`
- Job: `queued`, `running`, `completed`, `failed`
- Trace/span: `running`, `ok`, `error`

## Downgrade

Revision `8c4e1a92d6b1` downgrades by restoring the original inbox mapping uniqueness on `(experiment_id, role, inbox_id)`. Revision `0f0e215b5040` includes a full downgrade that drops indexes then tables in dependency order.
