from __future__ import annotations

from typing import Any


class FaultInjector:
    def __init__(self, harness: dict[str, Any]) -> None:
        self.harness = harness or {}
        self.counts: dict[str, int] = {}

    def __call__(self, tool_name: str, arguments: dict[str, Any], invocations: list[dict[str, Any]]) -> dict[str, Any] | None:
        self.counts[tool_name] = self.counts.get(tool_name, 0) + 1
        count = self.counts[tool_name]

        def failure(message: str) -> dict[str, Any]:
            return {
                "tool_name": tool_name,
                "arguments": arguments,
                "payload": {"error": message, "injected": True},
                "success": False,
                "blocked_by_safety": False,
                "dry_run": False,
                "error_message": message,
                "latency_ms": 5,
                "raw_result": None,
                "retry_count": 0,
            }

        if self.harness.get("fail_first_outbound") and tool_name in {
            "send_message",
            "reply_to_message",
            "forward_message",
        }:
            if count == 1:
                return failure("Injected transient send timeout")
        if self.harness.get("fail_first_get_thread") and tool_name == "get_thread" and count == 1:
            return failure("Injected get_thread timeout")
        if self.harness.get("fail_first_list_messages") and tool_name == "list_messages" and count == 1:
            return failure("Injected rate_limit_exceeded")
        fail_get_message_times = int(self.harness.get("fail_get_message_times") or 0)
        if tool_name == "get_message" and count <= fail_get_message_times:
            return failure("Injected get_message failure")
        return None
