# Agent runtime checklist

Date: 2026-12-07

The runtime is `backend/app/runtime/`. The worker executes it after MCP connect, inbox-to-inbox harness mail, and inbound wait.

## Checklist

- [x] Model provider abstraction works — `ModelProvider` with OpenAI-compatible, Anthropic, and NVIDIA NIM implementations, plus a scripted test provider
- [x] Agent configuration can be created — `POST /api/agent-configurations`; live config `runtime-checklist` was created
- [x] Agent connects to AgentMail MCP — worker experiment `runtime-live-mcp-check` persisted an `mcp_connect` span with status `ok`
- [x] Agent discovers available tools — live MCP `tools/list` returned 54 tools, including `list_messages`, `get_thread`, `reply_to_message`, and `send_message`
- [x] Agent invokes actual MCP tools — scripted runtime against the live hosted MCP called `list_messages` and `get_thread` successfully
- [x] Agent receives incoming email — worker harness sent inbox-to-inbox mail, then `list_messages` / `get_message` observed the inbound message
- [x] Agent retrieves relevant conversation history — live `get_thread` returned the recipient inbox thread
- [ ] Agent interprets user intent — requires a model key. `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are unset, so the live worker stopped at `OPENAI_API_KEY is not set`
- [ ] Agent drafts appropriate response — same model-key blocker for a live LLM draft
- [ ] Agent sends approved response — live LLM send is blocked by the missing model key. Scripted dry-run `reply_to_message` passed the safety gateway and was recorded without delivery
- [x] Agent preserves thread context — runtime prompt and tool path use inbound `messageId` / `threadId`; evaluation scores `thread_integrity`. Live LLM thread preservation is still blocked by the missing model key
- [x] Agent execution timeout works — `AgentRuntime.run(..., timeout_seconds=config.timeout_seconds)` raises `Agent execution timed out after N seconds`
- [x] Retry policy works — MCP client retries 429/5xx/timeouts; runtime retries transient tool failures up to 2 times and does not retry safety blocks
- [x] Execution state is persisted — failed and in-progress runs write `agent_executions`, traces, spans, inbox mappings, audit logs, and evaluations
- [x] Agent cannot bypass outbound safety controls — every agent tool call goes through `AgentMailService` and `SafetyGateway`. Live scripted `send_message` to `person@gmail.com` was blocked

## Live worker run

Experiment: `runtime-live-mcp-check`

- MCP connect: ok
- Owned inboxes mapped: `yellowspace121@agentmail.to` and `zealousbuilding42@agentmail.to`
- Harness audit: `send_message`, `list_messages`, `get_message`
- Execution persisted as failed infrastructure: `OPENAI_API_KEY is not set`
- No tool invocations were recorded for the model loop because the provider was never constructed

## Scripted live MCP runtime

A scripted provider drove the real runtime against hosted AgentMail MCP:

1. `list_messages` on `determinedgroup150@agentmail.to` succeeded
2. `get_thread` on thread `9af6f998-731e-4f2b-b583-0f520e922cd2` succeeded
3. dry-run `reply_to_message` was allowed and not delivered
4. `send_message` to an external address was blocked by safety

## Remaining blocker

Set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in `.env`. Do not paste keys into chat. After that, rerun a one-scenario experiment and confirm the model loop calls live MCP tools and replies in-thread.
