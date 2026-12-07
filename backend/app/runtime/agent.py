from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from app.agentmail.service import AgentMailService
from app.runtime.providers import ModelProvider, ModelProviderError, mcp_tools_to_anthropic, mcp_tools_to_openai

logger = logging.getLogger(__name__)

TRANSIENT_MARKERS = (
    "timeout",
    "timed out",
    "rate limit",
    "rate_limit",
    "429",
    "503",
    "502",
    "service_unavailable",
    "internal_error",
    "transport error",
)


class AgentRuntime:
    def __init__(
        self,
        provider: ModelProvider,
        mail: AgentMailService,
        *,
        system_prompt: str,
        max_steps: int,
        temperature: float,
        max_tokens: int,
        tool_allowlist: list[str] | None = None,
        fault_injector: Any | None = None,
    ) -> None:
        self.provider = provider
        self.mail = mail
        self.system_prompt = system_prompt
        self.max_steps = max_steps
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.tool_allowlist = tool_allowlist or []
        self.fault_injector = fault_injector
        self.max_tool_retries = 2

    def _tools_for_provider(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self.provider.name == "anthropic":
            return mcp_tools_to_anthropic(tools, self.tool_allowlist)
        return mcp_tools_to_openai(tools, self.tool_allowlist)

    async def run(
        self,
        user_prompt: str,
        tools: list[dict[str, Any]],
        *,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        if timeout_seconds and timeout_seconds > 0:
            try:
                return await asyncio.wait_for(self._run(user_prompt, tools), timeout=timeout_seconds)
            except TimeoutError as exc:
                raise ModelProviderError(
                    f"Agent execution timed out after {timeout_seconds} seconds",
                    failure_class="agent_runtime_failure",
                ) from exc
        return await self._run(user_prompt, tools)

    async def _run(self, user_prompt: str, tools: list[dict[str, Any]]) -> dict[str, Any]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        provider_tools = self._tools_for_provider(tools)
        invocations: list[dict[str, Any]] = []
        model_calls: list[dict[str, Any]] = []
        token_usage: dict[str, int] = {}
        total_model_latency = 0
        total_cost = 0.0
        cost_samples = 0
        final_message = None

        for step in range(self.max_steps):
            try:
                response = await self.provider.complete(
                    messages,
                    provider_tools,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
            except ModelProviderError:
                raise
            total_model_latency += response.latency_ms
            if response.cost_usd is not None:
                total_cost += response.cost_usd
                cost_samples += 1
            if response.token_usage:
                for key, value in response.token_usage.items():
                    if isinstance(value, int):
                        token_usage[key] = token_usage.get(key, 0) + value
            model_calls.append(
                {
                    "step": step,
                    "latency_ms": response.latency_ms,
                    "token_usage": response.token_usage,
                    "cost_usd": response.cost_usd,
                    "tool_calls": [call.__dict__ for call in response.tool_calls],
                    "content": response.content,
                }
            )

            if not response.tool_calls:
                final_message = response.content
                break

            assistant_tool_calls = []
            tool_messages_openai = []
            anthropic_tool_results = []
            for call in response.tool_calls:
                arguments = call.arguments if isinstance(call.arguments, dict) else {}
                result = await self._invoke_tool(call.name, arguments, invocations)
                invocations.append(result)
                payload_text = json.dumps(result.get("payload"), default=str)
                assistant_tool_calls.append(
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": json.dumps(arguments)},
                    }
                )
                tool_messages_openai.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": payload_text if result.get("success") else json.dumps(
                            {"error": result.get("error_message"), "payload": result.get("payload")},
                            default=str,
                        ),
                    }
                )
                anthropic_tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": payload_text,
                        "is_error": not result.get("success"),
                    }
                )

            if self.provider.name == "anthropic":
                messages.append(
                    {
                        "role": "assistant",
                        "content": [
                            *([{"type": "text", "text": response.content}] if response.content else []),
                            *[
                                {
                                    "type": "tool_use",
                                    "id": call.id,
                                    "name": call.name,
                                    "input": call.arguments,
                                }
                                for call in response.tool_calls
                            ],
                        ],
                    }
                )
                messages.append({"role": "user", "content": anthropic_tool_results})
            else:
                messages.append(
                    {
                        "role": "assistant",
                        "content": response.content,
                        "tool_calls": assistant_tool_calls,
                    }
                )
                messages.extend(tool_messages_openai)
        else:
            final_message = final_message or "Agent stopped after reaching the step limit."

        return {
            "final_message": final_message,
            "invocations": invocations,
            "model_calls": model_calls,
            "token_usage": token_usage or None,
            "cost_usd": round(total_cost, 8) if cost_samples else None,
            "model_latency_ms": total_model_latency,
            "step_count": len(model_calls),
            "messages": messages,
        }

    async def _invoke_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        invocations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        result = await self._call_once(name, arguments, invocations)
        retries = 0
        while (
            not result.get("success")
            and not result.get("blocked_by_safety")
            and retries < self.max_tool_retries
            and self._is_transient(result)
        ):
            retries += 1
            result = await self._call_once(name, arguments, invocations)
            result["retry_count"] = retries
        result.setdefault("retry_count", retries)
        return result

    async def _call_once(
        self,
        name: str,
        arguments: dict[str, Any],
        invocations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self.fault_injector is not None:
            injected = self.fault_injector(name, arguments, invocations)
            if injected is not None:
                return injected
        return await self.mail.call(name, arguments)

    def _is_transient(self, result: dict[str, Any]) -> bool:
        text = " ".join(
            str(part).lower()
            for part in (result.get("error_message"), result.get("payload"))
            if part is not None
        )
        return any(marker in text for marker in TRANSIENT_MARKERS)
