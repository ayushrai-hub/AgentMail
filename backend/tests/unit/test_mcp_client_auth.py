import httpx
import pytest

from app.mcp.client import AgentMailMcpClient
from app.mcp.protocol import McpProtocolError


def _jsonrpc(result: dict, request_id: int = 1) -> httpx.Response:
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": request_id, "result": result})


@pytest.mark.asyncio
async def test_mcp_client_requires_api_key():
    client = AgentMailMcpClient(api_key="")
    with pytest.raises(McpProtocolError, match="AGENTMAIL_API_KEY"):
        await client.connect()


@pytest.mark.asyncio
async def test_mcp_client_maps_http_401_without_retry():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"error": "Unauthorized"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = AgentMailMcpClient(api_key="am_test", http_client=http, retry_backoff_seconds=0)
        with pytest.raises(McpProtocolError, match="authentication failed"):
            await client.connect()
    assert calls["count"] == 1


@pytest.mark.asyncio
async def test_mcp_client_retries_rate_limit_then_succeeds():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        payload = request.content.decode()
        if calls["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"code": "rate_limit_exceeded"})
        if "initialize" in payload:
            return _jsonrpc(
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "serverInfo": {"name": "AgentMail"},
                }
            )
        if "notifications/initialized" in payload:
            return httpx.Response(202, json={})
        if "tools/list" in payload:
            return _jsonrpc({"tools": [{"name": "list_inboxes"}]}, request_id=2)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "result": {"structuredContent": {"inboxes": [], "count": 0}, "content": []},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = AgentMailMcpClient(api_key="am_test", http_client=http, retry_backoff_seconds=0)
        await client.connect()
        assert client.discovered_tools[0]["name"] == "list_inboxes"
        assert calls["count"] >= 4


@pytest.mark.asyncio
async def test_mcp_client_retries_timeout_then_succeeds():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            raise httpx.TimeoutException("simulated timeout")
        payload = request.content.decode()
        if "initialize" in payload:
            return _jsonrpc(
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "serverInfo": {"name": "AgentMail"},
                }
            )
        if "notifications/initialized" in payload:
            return httpx.Response(202, json={})
        if "tools/list" in payload:
            return _jsonrpc({"tools": [{"name": "list_inboxes"}]}, request_id=2)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "result": {"structuredContent": {"inboxes": [], "count": 0}, "content": []},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = AgentMailMcpClient(api_key="am_test", http_client=http, retry_backoff_seconds=0)
        await client.connect()
        assert calls["count"] >= 4


@pytest.mark.asyncio
async def test_mcp_client_treats_forbidden_tool_call_as_auth_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        payload = request.content.decode()
        if "initialize" in payload:
            return _jsonrpc(
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "serverInfo": {"name": "AgentMail"},
                }
            )
        if "notifications/initialized" in payload:
            return httpx.Response(202, json={})
        if "tools/list" in payload:
            return _jsonrpc({"tools": [{"name": "list_inboxes"}]}, request_id=2)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "result": {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": "Forbidden (HTTP 403) — the authenticated credential lacks permission for this action",
                        }
                    ],
                },
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = AgentMailMcpClient(api_key="am_invalid", http_client=http, retry_backoff_seconds=0)
        with pytest.raises(McpProtocolError, match="Forbidden"):
            await client.connect()


@pytest.mark.asyncio
async def test_mcp_http_403_is_permission_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "Forbidden"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = AgentMailMcpClient(api_key="am_test", http_client=http, retry_backoff_seconds=0)
        with pytest.raises(McpProtocolError, match="permission error"):
            await client.connect()
