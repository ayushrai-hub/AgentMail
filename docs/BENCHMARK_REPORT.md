# Benchmark report

Date: 2026-12-07  
Dataset: `email-agent-reliability` `1.0.1`  
Evaluation version: `1.0.0`  
Prompt version: `1.0.0`  
Mode: dry-run  
Hosted MCP: `https://mcp.agentmail.to/mcp`

This report uses persisted experiment records only. No metric was invented for the dashboard or this document.

## Environment at run time

| Check | Result |
| --- | --- |
| PostgreSQL `agentmail_lab` | Connected, Alembic head `8c4e1a92d6b1` |
| AgentMail API key | Configured |
| OpenAI / Anthropic keys | Not configured |
| External send | Disabled |
| Inbox plan | 3-inbox cap; harness reused owned inboxes |
| Daily send plan | 100 sends; later alt-openai scenarios hit HTTP 429 |

Because no model key was present, the agent runtime could not call a model. The harness still provisioned inboxes, sent inbound mail, persisted traces, and evaluated every scenario. Those failures are infrastructure failures, not successful agent tasks.

## Baseline

Experiment: `benchmark-baseline-1.0.1`  
Configuration: `primary-openai` / `gpt-4.1-mini`  
Status: completed  
Scenarios executed: 32  
Passed: 0  
Failed: 32  
Task completion rate: 0.0  
Failure category: `infrastructure_failure` on all 32  
Error: `OPENAI_API_KEY is not set`  
Difficulties executed: easy 7, medium 11, hard 14  
Inbox mappings persisted: 64  
Traces persisted: 32  
Average latency: unavailable  
Average cost per successful task: unavailable

## Configuration comparison

Experiment: `benchmark-alt-openai-1.0.1-run`  
Configuration: `alt-openai` / `gpt-4.1`  
Status: completed  
Scenarios executed: 32  
Passed: 0  
Failed: 32  
Task completion rate: 0.0  
Failure category: `infrastructure_failure` on all 32  

Observed infrastructure errors on the alt run:

- `OPENAI_API_KEY is not set` on 15 scenarios
- AgentMail daily send limit HTTP 429 on 17 scenarios

Latency and cost comparison columns are present on the Benchmark Comparison page. Both values remain empty because no successful model-backed task produced token usage or cost.

## Regression detection

Compared `benchmark-baseline-1.0.1` with `benchmark-alt-openai-1.0.1-run`.

- Overlapping scenarios: 32
- Regressions: 0
- Improvements: 0

Both configurations failed the same 32 scenarios under the current credential and send-limit constraints. That is a reproducible infrastructure outcome, not evidence of agent quality.

## Failure categories

Live persisted evaluations from these runs are classified as `infrastructure_failure`.

Deterministic evaluation tests cover at least five agent failure categories:

- `task_incomplete`
- `duplicate_send`
- `unauthorized_action`
- `context_loss`
- `infrastructure_failure`

## Reproducibility fields stored per experiment

- dataset version
- agent configuration name, version, provider, and model
- prompt version
- evaluation version
- execution settings (`max_steps`, `timeout_seconds`, `prompt_version`, `model`)
- dry-run flag
- per-scenario traces and evaluations

## Expansion

`backend/tests/unit/test_dataset_expansion.py` imports a 120-scenario dataset and confirms all 120 rows persist. The current published reliability dataset remains 32 scenarios.

## How to reproduce

1. Start PostgreSQL, apply migrations, and start the API, worker, and dashboard as described in the README.
2. Confirm `GET /health` shows database `ok`.
3. Create an experiment against dataset `email-agent-reliability` `1.0.1`.
4. Wait for the worker to finish. Inspect Overview, experiment detail, traces, failures, and benchmarks.
5. Compare two finished experiments with the same dataset and evaluation version.

A live agent-quality baseline requires a working model key. Until that key is configured, rerunning the same dataset and configuration should continue to persist infrastructure failures rather than fabricated pass rates.

## Remaining blockers

- Model API keys are empty, so agent task success cannot be measured live.
- AgentMail daily send limit was reached during the second 32-scenario run.
- No demo video has been recorded.
- Public cloud deployment was not performed. Local API, worker, dashboard, and PostgreSQL are running.
