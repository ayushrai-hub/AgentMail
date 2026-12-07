# Background worker architecture

The worker is a separate long-running process. It is not started by FastAPI request handlers and is not intended for serverless request timeouts.

## Process

```bash
cd backend
python -m app.worker.loop
```

Entry points:

- `backend/app/worker/loop.py` — poll/claim/execute loop
- `backend/app/worker/runner.py` — experiment and scenario execution
- `backend/app/worker/faults.py` — scenario-declared tool fault injection
- `backend/app/worker/__main__.py` — `python -m app.worker`

The API only enqueues work:

1. `POST /api/experiments` inserts the experiment, scenario rows, and a `jobs` row with `status=queued`.
2. The worker polls every 2 seconds.
3. On PostgreSQL it claims one queued job with `SELECT ... FOR UPDATE SKIP LOCKED`.
4. The job is marked `running`, `attempts` is incremented, and `locked_by` records `hostname:pid`.
5. `run_experiment()` executes the experiment.
6. Job handling:
   - If `run_experiment()` returns after persisting a `completed` or handled `failed` experiment, the job is marked `completed`.
   - Uncaught exceptions mark the job `failed`, store `last_error`, and fail a still-running experiment.
   - Failed experiments and scenario rows stay in the database.

SQLite tests claim the oldest queued job without `SKIP LOCKED`. Production uses PostgreSQL.

## Experiment lifecycle

```
queued job
  -> experiment.status = running
  -> start experiment trace
  -> MCP connect span
  -> for each queued scenario:
        provision/reuse owned inboxes
        harness sends history + initial mail
        wait for inbound by polling
        agent tool loop against live MCP tools, bounded by config.timeout_seconds
        persist tool invocations and model/tool spans
        deterministic evaluation
        optional LLM judge (advisory)
  -> summarize experiment
  -> experiment.status = completed
```

Caught `McpProtocolError`, `AgentMailIntegrationError`, and `ModelProviderError` are treated as handled infrastructure failures. The experiment is marked `failed`, traces and evaluations are persisted, and the job loop still marks the job `completed` because the failure was recorded.

If MCP authentication, AgentMail, or the model provider fails:

- unfinished scenarios are marked `failed`
- each unfinished scenario gets an execution, evaluation, assertion, and inspectable trace
- failure class is `infrastructure` or `agent`
- the experiment is preserved as `failed`

## Isolation and safety

- Harness mail is inbox-to-inbox between owned AgentMail inboxes.
- Agent outbound tools go through `SafetyGateway`.
- Automated experiments keep `allow_external_send=false`.
- Dry-run is true when the experiment flag, `LAB_DRY_RUN`, or `lab_settings.dry_run.enabled` is true.
- Destructive tools are blocked for the agent actor.
- Outbound decisions are written to `audit_logs`.

## Persistence written by the worker

- experiment / scenario status and summary
- inbox mappings
- traces and spans, including MCP connect and evaluation
- tool invocations
- evaluation results and assertions
- optional judge evaluations
- audit logs

## Operational notes

- Run exactly one or more workers; `SKIP LOCKED` prevents double-claim.
- Restart the worker after code changes. It does not auto-reload.
- Missing `AGENTMAIL_API_KEY` causes a persisted infrastructure failure, not a silent skip.
- The API process also backfills missing execution traces on startup for older failed runs.

## Deployment

Do not run `python -m app.worker.loop` as a Vercel Function. The loop never returns. Host it as a persistent process. [DEPLOYMENT.md](DEPLOYMENT.md) describes the container and VM options, including the `backend/Dockerfile` command override `python -m app.worker.loop`.
