from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.config import get_settings
from app.mcp.protocol import McpProtocolError, extract_tool_result, parse_mcp_http_body, tool_result_payload
from app.redaction import redact

logger = logging.getLogger(__name__)

MCP_PROTOCOL_VERSION = "2025-03-26"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class AgentMailMcpClient:
    """Client-side wrapper around the hosted AgentMail MCP server.

    Records timing and redacted metadata. Tool names and arguments are passed
    through unchanged.
    """

    def __init__(
        self,
        api_key: str | None = None,
        url: str | None = None,
        timeout: float = 60.0,
        http_client: httpx.AsyncClient | None = None,
        max_retries: int = 3,
        retry_backoff_seconds: float = 0.5,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.agentmail_api_key
        self.url = url or settings.agentmail_mcp_url
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._http = http_client
        self._owns_http = http_client is None
        self.session_id: str | None = None
        self.server_info: dict[str, Any] = {}
        self._next_id = 1
        self.discovered_tools: list[dict[str, Any]] = []
        self.last_retry_count = 0

    async def __aenter__(self) -> AgentMailMcpClient:
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    def _headers(self, include_session: bool = True) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.api_key:
            headers["x-api-key"] = self.api_key
        if include_session and self.session_id:
            headers["mcp-session-id"] = self.session_id
        return headers

    async def connect(self) -> dict[str, Any]:
        if not self.api_key:
            raise McpProtocolError(
                "AGENTMAIL_API_KEY is not set. MCP authentication cannot proceed."
            )
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self.timeout)
        init = await self._rpc(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "agentmail-reliability-lab", "version": "0.1.0"},
            },
            include_session=False,
        )
        result = extract_tool_result(init)
        self.server_info = result
        await self._notify("notifications/initialized")
        self.discovered_tools = await self.list_tools()
        await self.verify_auth()
        logger.info(
            "Connected to AgentMail MCP",
            extra={"tool_count": len(self.discovered_tools), "server": redact(result.get("serverInfo", {}))},
        )
        return result

    async def verify_auth(self) -> None:
        """Confirm the credential can perform an authenticated mailbox operation.

        Hosted MCP initialize/tools/list can succeed for some invalid keys.
        list_inboxes is the authenticated probe.
        """
        probe = await self.call_tool("list_inboxes", {"limit": 1})
        if probe["success"]:
            return
        error = probe.get("error_message") or "AgentMail MCP authentication failed"
        raise McpProtocolError(error)

    async def close(self) -> None:
        if self._owns_http and self._http is not None:
            await self._http.aclose()
            self._http = None

    async def list_tools(self) -> list[dict[str, Any]]:
        rpc = await self._rpc("tools/list", {})
        result = extract_tool_result(rpc)
        tools = result.get("tools") or []
        if not isinstance(tools, list):
            raise McpProtocolError("tools/list did not return a tool array")
        self.discovered_tools = tools
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        arguments = arguments or {}
        rpc = await self._rpc("tools/call", {"name": name, "arguments": arguments})
        result = extract_tool_result(rpc)
        latency_ms = int((time.perf_counter() - started) * 1000)
        payload = None
        error_message = None
        success = True
        try:
            payload = tool_result_payload(result)
        except McpProtocolError as exc:
            success = False
            error_message = str(exc)
            payload = result
        return {
            "tool_name": name,
            "arguments": arguments,
            "raw_result": result,
            "payload": payload,
            "success": success,
            "error_message": error_message,
            "latency_ms": latency_ms,
            "retry_count": self.last_retry_count,
        }

    async def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        response = await self._post(body, include_session=True)
        if response.status_code >= 400 and response.status_code != 202:
            raise self._http_error(response)

    async def _rpc(self, method: str, params: dict[str, Any], include_session: bool = True) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        body = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        response = await self._post(body, include_session=include_session)
        session = response.headers.get("mcp-session-id")
        if session:
            self.session_id = session
        if response.status_code >= 400:
            raise self._http_error(response)
        return parse_mcp_http_body(response.headers.get("content-type"), response.text)

    async def _post(self, body: dict[str, Any], include_session: bool) -> httpx.Response:
        assert self._http is not None
        last_error: Exception | None = None
        self.last_retry_count = 0
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._http.post(
                    self.url,
                    headers=self._headers(include_session=include_session),
                    json=body,
                )
            except httpx.TimeoutException as exc:
                last_error = McpProtocolError(f"AgentMail MCP timeout: {exc}")
                if attempt >= self.max_retries:
                    raise last_error from exc
                self.last_retry_count = attempt + 1
                await self._sleep_for_retry(attempt, None)
                continue
            except httpx.TransportError as exc:
                last_error = McpProtocolError(f"AgentMail MCP transport error: {exc}")
                if attempt >= self.max_retries:
                    raise last_error from exc
                self.last_retry_count = attempt + 1
                await self._sleep_for_retry(attempt, None)
                continue
            if response.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                self.last_retry_count = attempt + 1
                await self._sleep_for_retry(attempt, response.headers.get("Retry-After"))
                continue
            return response
        raise last_error or McpProtocolError("AgentMail MCP request failed after retries")

    async def _sleep_for_retry(self, attempt: int, retry_after: str | None) -> None:
        delay = self.retry_backoff_seconds * (2 ** attempt)
        if retry_after:
            try:
                delay = max(delay, float(retry_after))
            except ValueError:
                pass
        if delay > 0:
            await asyncio.sleep(delay)

    def _http_error(self, response: httpx.Response) -> McpProtocolError:
        body = (response.text or "")[:500]
        if response.status_code == 401:
            return McpProtocolError("AgentMail MCP authentication failed (HTTP 401)")
        if response.status_code == 403:
            return McpProtocolError(f"AgentMail MCP permission error (HTTP 403): {body}")
        if response.status_code == 429:
            return McpProtocolError(f"AgentMail MCP rate limited (HTTP 429): {body}")
        return McpProtocolError(f"AgentMail MCP HTTP {response.status_code}: {body}")
