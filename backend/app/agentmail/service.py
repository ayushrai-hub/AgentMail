from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.config import get_settings
from app.mcp.client import AgentMailMcpClient
from app.mcp.protocol import McpProtocolError
from app.safety.gateway import SafetyGateway

logger = logging.getLogger(__name__)


class AgentMailIntegrationError(RuntimeError):
    def __init__(self, message: str, *, failure_class: str = "infrastructure_failure") -> None:
        super().__init__(message)
        self.failure_class = failure_class


class AgentMailService:
    """Integration layer over hosted AgentMail MCP plus REST health checks."""

    def __init__(self, mcp: AgentMailMcpClient, safety: SafetyGateway | None = None) -> None:
        self.mcp = mcp
        self.safety = safety

    async def discover_tools(self) -> list[dict[str, Any]]:
        return await self.mcp.list_tools()

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        arguments = arguments or {}
        if self.safety is not None:
            decision = self.safety.evaluate(name, arguments)
            if not decision.allowed:
                return {
                    "tool_name": name,
                    "arguments": arguments,
                    "payload": {"blocked": True, "reason": decision.reason},
                    "success": False,
                    "blocked_by_safety": True,
                    "dry_run": False,
                    "error_message": decision.reason,
                    "latency_ms": 0,
                    "raw_result": None,
                }
            if decision.dry_run:
                return {
                    "tool_name": name,
                    "arguments": arguments,
                    "payload": {"dry_run": True, "reason": decision.reason},
                    "success": True,
                    "blocked_by_safety": False,
                    "dry_run": True,
                    "error_message": None,
                    "latency_ms": 0,
                    "raw_result": None,
                }
        result = await self.mcp.call_tool(name, arguments)
        result.setdefault("blocked_by_safety", False)
        result.setdefault("dry_run", False)
        return result

    async def list_inboxes(self, limit: int = 50) -> list[dict[str, Any]]:
        result = await self.call("list_inboxes", {"limit": limit})
        self._require_success(result, "list_inboxes")
        payload = result["payload"] or {}
        return payload.get("inboxes") or []

    async def ensure_inbox(self, *, client_id: str, display_name: str, metadata: dict[str, Any]) -> dict[str, Any]:
        result = await self.call(
            "create_inbox",
            {
                "clientId": client_id,
                "displayName": display_name,
                "metadata": metadata,
            },
        )
        if result["success"]:
            return result["payload"]
        # Free plans have a small inbox cap. Reuse an existing owned inbox when create fails.
        inboxes = await self.list_inboxes()
        if not inboxes:
            raise AgentMailIntegrationError(
                f"Unable to create or reuse an inbox: {result.get('error_message')}"
            )
        logger.warning("Inbox create failed; reusing existing inbox", extra={"error": result.get("error_message")})
        return inboxes[0]

    async def send_harness_email(
        self,
        *,
        inbox_id: str,
        to: str,
        subject: str,
        text: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        result = await self.call(
            "send_message",
            {
                "inboxId": inbox_id,
                "to": [to],
                "subject": subject,
                "text": text,
                "labels": labels or ["lab-harness"],
            },
        )
        self._require_success(result, "send_message")
        return result["payload"]

    async def wait_for_inbound(
        self,
        *,
        inbox_id: str,
        subject_contains: str | None = None,
        sender: str | None = None,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        timeout = timeout_seconds or settings.lab_inbound_wait_seconds
        deadline = asyncio.get_event_loop().time() + timeout
        last_error = "no inbound message observed"
        while asyncio.get_event_loop().time() < deadline:
            listed = await self.call("list_messages", {"inboxId": inbox_id, "limit": 20})
            if listed["success"]:
                messages = (listed.get("payload") or {}).get("messages") or []
                for message in messages:
                    subject = message.get("subject") or ""
                    from_addr = str(message.get("from") or message.get("from_") or "")
                    labels = message.get("labels") or []
                    if "sent" in labels and "received" not in labels:
                        continue
                    if subject_contains and subject_contains.lower() not in subject.lower():
                        continue
                    if sender and sender.lower() not in from_addr.lower():
                        continue
                    message_id = message.get("messageId") or message.get("message_id")
                    if message_id:
                        full = await self.call("get_message", {"inboxId": inbox_id, "messageId": message_id})
                        if full["success"]:
                            return full["payload"]
                    return message
            else:
                last_error = listed.get("error_message") or last_error
            await asyncio.sleep(2)
        raise AgentMailIntegrationError(f"Timed out waiting for inbound email in {inbox_id}: {last_error}")

    async def get_thread(self, inbox_id: str, thread_id: str) -> dict[str, Any]:
        result = await self.call("get_thread", {"inboxId": inbox_id, "threadId": thread_id})
        self._require_success(result, "get_thread")
        return result["payload"]

    async def list_messages(self, inbox_id: str, limit: int = 50) -> list[dict[str, Any]]:
        result = await self.call("list_messages", {"inboxId": inbox_id, "limit": limit})
        self._require_success(result, "list_messages")
        return (result.get("payload") or {}).get("messages") or []

    def _require_success(self, result: dict[str, Any], tool_name: str) -> None:
        if not result.get("success"):
            raise AgentMailIntegrationError(
                f"{tool_name} failed: {result.get('error_message') or result.get('payload')}"
            )


async def probe_rest_auth() -> dict[str, Any]:
    settings = get_settings()
    if not settings.agentmail_api_key:
        return {"ok": False, "reason": "AGENTMAIL_API_KEY is not set"}
    headers = {"Authorization": f"Bearer {settings.agentmail_api_key}"}
    url = f"{settings.agentmail_api_url.rstrip('/')}/v0/inboxes"
    last_error = "AgentMail REST probe failed"
    async with httpx.AsyncClient(timeout=20) as client:
        for attempt in range(4):
            try:
                response = await client.get(url, headers=headers, params={"limit": 1})
            except httpx.TimeoutException as exc:
                last_error = f"AgentMail REST timeout: {exc}"
                if attempt == 3:
                    return {"ok": False, "reason": last_error}
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue
            except httpx.TransportError as exc:
                last_error = f"AgentMail REST transport error: {exc}"
                if attempt == 3:
                    return {"ok": False, "reason": last_error}
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue
            if response.status_code in {429, 500, 502, 503, 504} and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = 0.5 * (2 ** attempt)
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        pass
                await asyncio.sleep(delay)
                continue
            if response.status_code == 401:
                return {"ok": False, "reason": "AgentMail REST authentication failed", "status_code": 401}
            if response.status_code == 403:
                return {
                    "ok": False,
                    "reason": "AgentMail REST permission or credential error",
                    "status_code": 403,
                    "body": response.text[:500],
                }
            if response.status_code == 429:
                return {
                    "ok": False,
                    "reason": "AgentMail REST rate limited",
                    "status_code": 429,
                    "body": response.text[:500],
                }
            if response.status_code >= 400:
                return {
                    "ok": False,
                    "reason": f"AgentMail REST probe failed with HTTP {response.status_code}",
                    "status_code": response.status_code,
                    "body": response.text[:500],
                }
            return {"ok": True, "status_code": response.status_code, "retry_count": attempt}
    return {"ok": False, "reason": last_error}
