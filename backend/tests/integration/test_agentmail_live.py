import asyncio
import os

import pytest

from app.agentmail.service import probe_rest_auth
from app.mcp.client import AgentMailMcpClient
from app.mcp.protocol import McpProtocolError

pytestmark = pytest.mark.skipif(
    not os.getenv("AGENTMAIL_API_KEY"),
    reason="AGENTMAIL_API_KEY is not set; live AgentMail integration tests skipped",
)


@pytest.mark.asyncio
async def test_rest_auth_and_mcp_tool_discovery():
    rest = await probe_rest_auth()
    assert rest["ok"] is True, rest
    client = AgentMailMcpClient()
    try:
        await client.connect()
        names = {tool["name"] for tool in client.discovered_tools}
        for required in ["list_inboxes", "create_inbox", "send_message", "reply_to_message", "get_thread", "list_messages"]:
            assert required in names
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_inbox_to_inbox_send_receive_reply():
    client = AgentMailMcpClient()
    try:
        await client.connect()
        created_a = await client.call_tool(
            "create_inbox",
            {"clientId": "lab-itest-agent-v1", "displayName": "Lab ITest Agent"},
        )
        created_b = await client.call_tool(
            "create_inbox",
            {"clientId": "lab-itest-counter-v1", "displayName": "Lab ITest Counterpart"},
        )
        if not created_a["success"] or not created_b["success"]:
            listed = await client.call_tool("list_inboxes", {"limit": 10})
            inboxes = (listed.get("payload") or {}).get("inboxes") or []
            if len(inboxes) < 2:
                pytest.skip(f"Need two inboxes for live test: {created_a.get('error_message')} / {created_b.get('error_message')}")
            inbox_a, inbox_b = inboxes[0]["inboxId"], inboxes[1]["inboxId"]
        else:
            inbox_a = created_a["payload"]["inboxId"]
            inbox_b = created_b["payload"]["inboxId"]

        sent = await client.call_tool(
            "send_message",
            {
                "inboxId": inbox_b,
                "to": [inbox_a],
                "subject": "Lab integration ping",
                "text": "Integration test message for reliability lab.",
            },
        )
        if not sent["success"] and "Daily send limit exceeded" in (sent.get("error_message") or ""):
            pytest.skip(sent.get("error_message") or "AgentMail daily send limit exceeded")
        assert sent["success"], sent
        messages = []
        listed = None
        for _ in range(15):
            listed = await client.call_tool("list_messages", {"inboxId": inbox_a, "limit": 10})
            assert listed["success"], listed
            messages = (listed.get("payload") or {}).get("messages") or []
            inbound = [
                item
                for item in messages
                if (item.get("subject") or "") == "Lab integration ping"
                and "received" in (item.get("labels") or [])
            ]
            if inbound:
                messages = inbound
                break
            await asyncio.sleep(2)
        assert messages, f"Expected inbound message in agent inbox: {listed}"
        message_id = messages[0].get("messageId")
        thread_id = messages[0].get("threadId")
        full = await client.call_tool("get_message", {"inboxId": inbox_a, "messageId": message_id})
        assert full["success"], full
        thread = await client.call_tool("get_thread", {"inboxId": inbox_a, "threadId": thread_id})
        assert thread["success"], thread
        reply = await client.call_tool(
            "reply_to_message",
            {"inboxId": inbox_a, "messageId": message_id, "text": "Integration reply from agent inbox."},
        )
        assert reply["success"], reply
        assert reply["payload"]["threadId"] == thread_id
    except McpProtocolError as exc:
        pytest.fail(str(exc))
    finally:
        await client.close()
