# Live AgentMail verification

Date: 2026-12-07

This records an actual hosted AgentMail MCP session through the official AgentMail MCP plugin (OAuth). It is not a simulated tool catalog.

## Account

- Organization: Ayush’s organization
- Organization selection tools were available because this was an OAuth session
- Inbox count before lab setup: 0

## Inboxes created with idempotent client IDs

- Agent: `determinedgroup150@agentmail.to` (`clientId=lab-agent-default-v1`)
- Counterpart: `zealousbuilding42@agentmail.to` (`clientId=lab-counter-default-v1`)

## Controlled inbox-to-inbox run

1. `send_message` from the counterpart inbox to the agent inbox succeeded.
2. `list_messages` on the agent inbox returned the inbound ping with `received` label.
3. `get_message` returned the full body.
4. `get_thread` on the agent inbox returned the inbound conversation.
5. `reply_to_message` used the inbound `messageId` with angle brackets and stayed on the agent inbox thread.
6. The counterpart inbox received `Re: Lab integration ping` on its own thread.

## Observed thread ID behavior

The sender and recipient inboxes used different `threadId` values for the same RFC message:

- Sender/counterpart thread: `d6b5dfc2-5e8f-4852-adb9-9d886a016eed`
- Recipient/agent thread: `2790d219-7af6-48a2-b4a7-31efc57f8689`

The reply kept:

- agent inbox `threadId` equal to the inbound agent thread
- counterpart `inReplyTo` / `references` equal to the original `messageId`

Evaluation therefore uses the recipient inbox thread ID, not the sender's thread ID.

## Checklist re-run

A second inbox-to-inbox run on 2026-12-07 used subject `Lab checklist ping 2026-12-07T16:30`. The reply stayed on the recipient thread `9af6f998-731e-4f2b-b583-0f520e922cd2`. Full checklist evidence is in [AGENTMAIL_INTEGRATION.md](AGENTMAIL_INTEGRATION.md).

## Remaining lab runtime limitation

The FastAPI worker authenticates to `https://mcp.agentmail.to/mcp` with `AGENTMAIL_API_KEY`. The Cursor AgentMail plugin session is OAuth and does not expose a reusable API key to the backend. Until `AGENTMAIL_API_KEY` is set, dashboard experiments still persist infrastructure failures instead of claiming live worker MCP success.

No mail was sent to external human recipients during this verification.
