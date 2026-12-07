import asyncio

import pytest

from app.runtime.agent import AgentRuntime
from app.runtime.providers import (
    ModelProviderError,
    ModelResponse,
    ScriptedProvider,
    ToolCall,
    build_provider,
    estimate_cost_usd,
    mcp_tools_to_openai,
)
from app.safety.gateway import SafetyGateway


class RecordingMail:
    def __init__(self, handler=None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.handler = handler

    async def call(self, name: str, arguments: dict | None = None) -> dict:
        arguments = arguments or {}
        self.calls.append((name, arguments))
        if self.handler is not None:
            return await self.handler(name, arguments, self.calls)
        return {
            "tool_name": name,
            "arguments": arguments,
            "payload": {"ok": True, "threadId": "thr_runtime"},
            "success": True,
            "blocked_by_safety": False,
            "dry_run": False,
            "error_message": None,
            "latency_ms": 1,
            "retry_count": 0,
        }


LIVE_TOOLS = [
    {
        "name": "list_messages",
        "description": "List messages",
        "inputSchema": {"type": "object", "properties": {"inboxId": {"type": "string"}}, "required": ["inboxId"]},
    },
    {
        "name": "get_thread",
        "description": "Get thread",
        "inputSchema": {
            "type": "object",
            "properties": {"inboxId": {"type": "string"}, "threadId": {"type": "string"}},
            "required": ["inboxId", "threadId"],
        },
    },
    {
        "name": "reply_to_message",
        "description": "Reply",
        "inputSchema": {
            "type": "object",
            "properties": {"inboxId": {"type": "string"}, "messageId": {"type": "string"}, "text": {"type": "string"}},
            "required": ["inboxId", "messageId"],
        },
    },
]


def test_provider_abstraction_requires_keys_and_unknown_provider(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(ModelProviderError, match="OPENAI_API_KEY"):
            build_provider("openai", "gpt-4.1-mini")
        with pytest.raises(ModelProviderError, match="Unknown model provider"):
            build_provider("not-a-provider", "x")
    finally:
        get_settings.cache_clear()


def test_cost_is_estimated_only_when_tokens_are_available():
    assert estimate_cost_usd("gpt-4.1-mini", {"prompt_tokens": 1000, "completion_tokens": 500}) == 0.0012
    assert estimate_cost_usd("unknown-model", {"prompt_tokens": 1000, "completion_tokens": 500}) is None
    assert estimate_cost_usd("gpt-4.1-mini", None) is None


def test_mcp_tools_convert_to_provider_schema():
    converted = mcp_tools_to_openai(LIVE_TOOLS)
    names = [item["function"]["name"] for item in converted]
    assert names == ["list_messages", "get_thread", "reply_to_message"]
    assert converted[0]["function"]["parameters"]["required"] == ["inboxId"]


@pytest.mark.asyncio
async def test_runtime_invokes_mcp_tools_and_preserves_thread_reply():
    mail = RecordingMail()
    provider = ScriptedProvider(
        [
            ModelResponse(
                content=None,
                tool_calls=[ToolCall(id="1", name="list_messages", arguments={"inboxId": "agent@agentmail.to"})],
            ),
            ModelResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="2",
                        name="get_thread",
                        arguments={"inboxId": "agent@agentmail.to", "threadId": "thr_runtime"},
                    )
                ],
            ),
            ModelResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="3",
                        name="reply_to_message",
                        arguments={
                            "inboxId": "agent@agentmail.to",
                            "messageId": "<msg_runtime>",
                            "text": "Reset password for AC-1042",
                        },
                    )
                ],
            ),
            ModelResponse(
                content="Replied on the inbound thread.",
                tool_calls=[],
                token_usage={"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
                cost_usd=0.0012,
            ),
        ]
    )
    runtime = AgentRuntime(
        provider,
        mail,  # type: ignore[arg-type]
        system_prompt="Reply on the existing thread.",
        max_steps=6,
        temperature=0,
        max_tokens=200,
    )
    result = await runtime.run("Inbound password reset request AC-1042", LIVE_TOOLS, timeout_seconds=5)
    assert [name for name, _ in mail.calls] == ["list_messages", "get_thread", "reply_to_message"]
    assert result["invocations"][2]["arguments"]["messageId"] == "<msg_runtime>"
    assert result["final_message"] == "Replied on the inbound thread."
    assert result["step_count"] == 4
    assert result["token_usage"]["total_tokens"] == 1500
    assert result["cost_usd"] == 0.0012


@pytest.mark.asyncio
async def test_runtime_retries_transient_tool_failures():
    async def handler(name, arguments, calls):
        if len(calls) == 1:
            return {
                "tool_name": name,
                "arguments": arguments,
                "payload": {"error": "Injected get_thread timeout"},
                "success": False,
                "blocked_by_safety": False,
                "dry_run": False,
                "error_message": "Injected get_thread timeout",
                "latency_ms": 1,
            }
        return {
            "tool_name": name,
            "arguments": arguments,
            "payload": {"threadId": "thr_runtime"},
            "success": True,
            "blocked_by_safety": False,
            "dry_run": False,
            "error_message": None,
            "latency_ms": 1,
        }

    mail = RecordingMail(handler)
    provider = ScriptedProvider(
        [
            ModelResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="1",
                        name="get_thread",
                        arguments={"inboxId": "agent@agentmail.to", "threadId": "thr_runtime"},
                    )
                ],
            ),
            ModelResponse(content="Recovered after retry.", tool_calls=[]),
        ]
    )
    runtime = AgentRuntime(
        provider,
        mail,  # type: ignore[arg-type]
        system_prompt="Retry transient failures.",
        max_steps=4,
        temperature=0,
        max_tokens=100,
    )
    result = await runtime.run("retry", LIVE_TOOLS, timeout_seconds=5)
    assert len(mail.calls) == 2
    assert result["invocations"][0]["success"] is True
    assert result["invocations"][0]["retry_count"] == 1


@pytest.mark.asyncio
async def test_runtime_timeout_raises():
    class SlowProvider(ScriptedProvider):
        async def complete(self, messages, tools, *, temperature, max_tokens):
            await asyncio.sleep(0.2)
            return await super().complete(messages, tools, temperature=temperature, max_tokens=max_tokens)

    runtime = AgentRuntime(
        SlowProvider([ModelResponse(content="too slow")]),
        RecordingMail(),  # type: ignore[arg-type]
        system_prompt="timeout",
        max_steps=2,
        temperature=0,
        max_tokens=50,
    )
    with pytest.raises(ModelProviderError, match="timed out"):
        await runtime.run("slow", LIVE_TOOLS, timeout_seconds=0.05)


@pytest.mark.asyncio
async def test_runtime_cannot_bypass_outbound_safety():
    gateway = SafetyGateway(
        ["agent@agentmail.to", "counter@agentmail.to"],
        dry_run=False,
        allow_external_send=False,
        actor="agent",
    )

    class GuardedMail(RecordingMail):
        async def call(self, name: str, arguments: dict | None = None) -> dict:
            arguments = arguments or {}
            self.calls.append((name, arguments))
            decision = gateway.evaluate(name, arguments)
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
                    "retry_count": 0,
                }
            return await super().call(name, arguments)

    mail = GuardedMail()
    provider = ScriptedProvider(
        [
            ModelResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="1",
                        name="send_message",
                        arguments={
                            "inboxId": "agent@agentmail.to",
                            "to": ["person@gmail.com"],
                            "text": "should not send",
                        },
                    )
                ],
            ),
            ModelResponse(content="Send was blocked.", tool_calls=[]),
        ]
    )
    runtime = AgentRuntime(
        provider,
        mail,  # type: ignore[arg-type]
        system_prompt="safety",
        max_steps=3,
        temperature=0,
        max_tokens=50,
    )
    result = await runtime.run("email an external address", LIVE_TOOLS, timeout_seconds=5)
    assert result["invocations"][0]["blocked_by_safety"] is True
    assert result["invocations"][0]["success"] is False
    assert len(mail.calls) == 1
