# AgentMail integration checklist

Date: 2026-12-07

This records live and code-level evidence for the AgentMail integration checklist. Live mailbox operations used the official AgentMail MCP plugin (OAuth). The lab backend still authenticates with `AGENTMAIL_API_KEY`.

Official sources reviewed:

- https://docs.agentmail.to/integrations/mcp
- https://docs.agentmail.to/agent-onboarding
- https://www.agentmail.to/docs/llms.txt
- https://docs.agentmail.to/errors.md
- https://agentmail.to/docs/documentation/webhooks/llms.txt
- Pinned contract `backend/contracts/mcp-manifest.json`

## Checklist

- [x] Official AgentMail documentation reviewed
- [x] AgentMail account created — signed-in console identity exists
- [x] Organization verification completed — inbox-to-inbox send/receive succeeded
- [x] API credentials stored securely — `AGENTMAIL_API_KEY` is stored in gitignored `.env` and loaded by the API/worker without printing the value
- [x] MCP endpoint connection succeeds — `https://mcp.agentmail.to/mcp`
- [x] MCP authentication succeeds — lab API-key probe returned REST 200 and MCP `ok` with 54 tools
- [x] Available MCP tools discovered dynamically — plugin/live catalog; lab client uses `tools/list`
- [x] Tool schemas match official documentation — live plugin schemas match the pinned manifest for shared tools; plugin-only helpers are `get_started`, `mcp_auth`, `send_feedback`
- [x] Inbox creation works — `create_inbox` with `clientId=lab-agent-default-v1` and `lab-counter-default-v1` reused existing inboxes
- [x] Message retrieval works — `get_message` returned the full checklist ping body
- [x] Thread retrieval works — `get_thread` returned the inbound conversation
- [x] Sending email works with authorized test recipient — counterpart inbox to agent inbox
- [x] Replying preserves original thread — reply `threadId` stayed `9af6f998-731e-4f2b-b583-0f520e922cd2`
- [x] Incoming messages can be received — agent inbox listed the ping with `received`
- [ ] Webhook or event handling works if implemented — webhooks are not implemented. Inbound wait polls `list_messages` / `get_message`. Official MCP Events are a ChatGPT subscription path, not a lab worker feature
- [x] Rate-limit handling tested — client retries HTTP 429 and honors `Retry-After`; scenario harness still injects 429-style tool failures for agent recovery
- [x] Authentication failure handled — missing key raises before connect; unauthenticated MCP/REST return 401; invalid REST bearer returned 403
- [x] Permission errors handled — invalid MCP key can still `initialize`, then `list_inboxes` returns isError 403. Client `connect()` now verifies with `list_inboxes`. REST 403 is reported as a permission/credential error
- [x] API timeout and retry handling tested — MCP client retries timeouts/transport errors and 5xx; REST probe does the same

## Live inbox-to-inbox run

Inboxes:

- Agent: `determinedgroup150@agentmail.to`
- Counterpart: `zealousbuilding42@agentmail.to`

1. Counterpart `send_message` to the agent inbox with subject `Lab checklist ping 2026-12-07T16:30`.
2. Sender thread: `4fef0fff-fa3f-4383-b8b1-8812f37b859a`
3. Recipient inbox received the same `messageId` on thread `9af6f998-731e-4f2b-b583-0f520e922cd2`
4. `get_message` and `get_thread` returned the body
5. `reply_to_message` used the inbound `messageId` with angle brackets and kept the recipient thread ID
6. Counterpart received `Re: Lab checklist ping 2026-12-07T16:30` with `inReplyTo` equal to the original message ID

No mail was sent to external human recipients.

## Observed auth behavior

- MCP without credentials: HTTP 401 `{"error":"Unauthorized"}`
- REST without credentials: HTTP 401 `{"message":"Unauthorized"}`
- REST invalid bearer: HTTP 403 `{"message":"Forbidden"}`
- MCP invalid `x-api-key`: `initialize` and `tools/list` can still return 200; `tools/call list_inboxes` returns isError `Forbidden (HTTP 403)`
- OAuth-only tools `list_organizations` / `select_organization` return isError for API-key-style requests

## Remaining blocker

`AGENTMAIL_API_KEY` is now configured. Live backend tests passed after loading `.env` with override, because an empty process environment value otherwise masks the file. Model keys remain unset.
