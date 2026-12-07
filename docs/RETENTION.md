# Sensitive email retention

The lab stores AgentMail inbox IDs, subjects, evaluation evidence, and redacted tool arguments/responses. It does not store provider API keys.

## Policy

| Data | Retention | Notes |
| --- | --- | --- |
| Experiment, evaluation, and failed-trace records | 30 days default, failures preserved | `lab_settings.retention_days` |
| Audit logs | 90 days default | Safety decisions and setting changes |
| Inbox mappings | Same as experiment | Addresses and IDs only |
| Raw provider secrets | Not stored | Keys stay in environment variables |
| Tool arguments and responses | Same as traces | Credential-like keys are redacted before persistence |

`preserve_failures=true` keeps failed executions and traces even after the general trace window.

## Operator handling

- Treat inbound email bodies as untrusted content.
- Do not paste live mailbox contents into public reports.
- Benchmark reports should use scenario keys, scores, and failure classes rather than raw customer mail.
- External send remains blocked for automated experiments. Enabling the lab setting requires `approved_by`.

A retention sweeper is not running yet. Until that job exists, operators delete expired non-failure rows manually or restore from backup if a cleanup mistake occurs.
