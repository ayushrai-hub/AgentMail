from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from anthropic import AsyncAnthropic
from openai import APIConnectionError, APIStatusError, AsyncOpenAI, AuthenticationError, RateLimitError

from app.config import get_settings
from app.redaction import redact_text


class ModelProviderError(RuntimeError):
    def __init__(self, message: str, *, failure_class: str = "infrastructure_failure") -> None:
        super().__init__(message)
        self.failure_class = failure_class


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelResponse:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    token_usage: dict[str, Any] | None = None
    latency_ms: int = 0
    raw: dict[str, Any] = field(default_factory=dict)
    cost_usd: float | None = None


class ModelProvider(ABC):
    name: str
    model: str

    @abstractmethod
    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ModelResponse:
        raise NotImplementedError


def mcp_tools_to_openai(tools: list[dict[str, Any]], allowlist: list[str] | None = None) -> list[dict[str, Any]]:
    converted = []
    allowed = set(allowlist or [])
    for tool in tools:
        name = tool.get("name")
        if not name:
            continue
        if allowed and name not in allowed:
            continue
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool.get("description") or "",
                    "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                },
            }
        )
    return converted


def mcp_tools_to_anthropic(tools: list[dict[str, Any]], allowlist: list[str] | None = None) -> list[dict[str, Any]]:
    converted = []
    allowed = set(allowlist or [])
    for tool in tools:
        name = tool.get("name")
        if not name:
            continue
        if allowed and name not in allowed:
            continue
        converted.append(
            {
                "name": name,
                "description": tool.get("description") or "",
                "input_schema": tool.get("inputSchema") or {"type": "object", "properties": {}},
            }
        )
    return converted


class OpenAICompatibleProvider(ModelProvider):
    name = "openai"

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        settings = get_settings()
        self.model = model
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.base_url = base_url or settings.openai_base_url
        if not self.api_key:
            raise ModelProviderError("OPENAI_API_KEY is not set")
        self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ModelResponse:
        import time

        started = time.perf_counter()
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools or None,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:  # provider errors must surface, not be swallowed
            raise ModelProviderError(f"OpenAI-compatible completion failed: {exc}") from exc
        return parse_openai_compatible_response(response, started=started, model=self.model)


class AnthropicProvider(ModelProvider):
    name = "anthropic"

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        settings = get_settings()
        self.model = model
        self.api_key = api_key if api_key is not None else settings.anthropic_api_key
        self.base_url = base_url or settings.anthropic_base_url
        if not self.api_key:
            raise ModelProviderError("ANTHROPIC_API_KEY is not set")
        self.client = AsyncAnthropic(api_key=self.api_key, base_url=self.base_url)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ModelResponse:
        import time

        started = time.perf_counter()
        system = ""
        converted = []
        for message in messages:
            if message["role"] == "system":
                system += (message.get("content") or "") + "\n"
                continue
            converted.append(message)
        try:
            response = await self.client.messages.create(
                model=self.model,
                system=system.strip() or None,
                messages=converted,
                tools=tools or None,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise ModelProviderError(f"Anthropic completion failed: {exc}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        content_text = []
        tool_calls = []
        for block in response.content:
            if block.type == "text":
                content_text.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(id=block.id, name=block.name, arguments=block.input or {}))
        usage = None
        if response.usage is not None:
            usage = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            }
        return ModelResponse(
            content="\n".join(content_text) or None,
            tool_calls=tool_calls,
            token_usage=usage,
            latency_ms=latency_ms,
            raw=response.model_dump(),
            cost_usd=estimate_cost_usd(self.model, usage),
        )


class NvidiaNimProvider(OpenAICompatibleProvider):
    """NVIDIA NIM via the OpenAI-compatible chat completions API."""

    name = "nvidia"

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        settings = get_settings()
        resolved_model = model or settings.nvidia_model
        if not resolved_model:
            raise ModelProviderError("NVIDIA_MODEL is not set")
        api_key = api_key if api_key is not None else settings.nvidia_api_key
        if not api_key:
            raise ModelProviderError("NVIDIA_API_KEY is not set")
        super().__init__(
            model=resolved_model,
            api_key=api_key,
            base_url=base_url or settings.nvidia_base_url,
        )

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ModelResponse:
        import time

        started = time.perf_counter()
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools or None,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise classify_nvidia_error(exc) from exc
        return parse_openai_compatible_response(response, started=started, model=self.model)


class ScriptedProvider(ModelProvider):
    """Deterministic provider used only by unit tests."""

    name = "scripted"

    def __init__(self, script: list[ModelResponse], model: str = "scripted-test") -> None:
        self.model = model
        self.script = list(script)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ModelResponse:
        if not self.script:
            return ModelResponse(content="No further scripted actions.", tool_calls=[], latency_ms=1)
        return self.script.pop(0)


def estimate_cost_usd(model: str, usage: dict[str, Any] | None) -> float | None:
    if not usage:
        return None
    prices = {
        "gpt-4.1-mini": (0.40 / 1_000_000, 1.60 / 1_000_000),
        "gpt-4.1": (2.00 / 1_000_000, 8.00 / 1_000_000),
        "claude-sonnet-4-5": (3.00 / 1_000_000, 15.00 / 1_000_000),
    }
    rates = prices.get(model)
    if rates is None:
        return None
    prompt = usage.get("prompt_tokens", usage.get("input_tokens"))
    completion = usage.get("completion_tokens", usage.get("output_tokens"))
    if not isinstance(prompt, int) or not isinstance(completion, int):
        return None
    return round(prompt * rates[0] + completion * rates[1], 8)


def parse_openai_compatible_response(response: Any, *, started: float, model: str) -> ModelResponse:
    import time

    latency_ms = int((time.perf_counter() - started) * 1000)
    choice = response.choices[0]
    tool_calls = []
    for call in choice.message.tool_calls or []:
        args = call.function.arguments or "{}"
        try:
            parsed = json.loads(args)
        except json.JSONDecodeError:
            parsed = {"_raw": args}
        tool_calls.append(ToolCall(id=call.id, name=call.function.name, arguments=parsed))
    usage = None
    if response.usage is not None:
        usage = {
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "total_tokens": response.usage.total_tokens,
        }
    return ModelResponse(
        content=choice.message.content,
        tool_calls=tool_calls,
        token_usage=usage,
        latency_ms=latency_ms,
        raw=response.model_dump(),
        cost_usd=estimate_cost_usd(model, usage),
    )


def classify_nvidia_error(exc: Exception) -> ModelProviderError:
    status = getattr(exc, "status_code", None)
    detail = redact_text(str(exc))
    if isinstance(exc, (AuthenticationError,)) or status in {401, 403}:
        return ModelProviderError("NVIDIA NIM authentication failed: invalid credentials")
    if isinstance(exc, RateLimitError) or status == 429:
        return ModelProviderError("NVIDIA NIM rate limited")
    if isinstance(exc, APIConnectionError):
        return ModelProviderError(f"NVIDIA NIM connection failed: {detail}")
    if isinstance(exc, APIStatusError) or status is not None:
        return ModelProviderError(f"NVIDIA NIM provider failure (HTTP {status}): {detail}")
    return ModelProviderError(f"NVIDIA NIM completion failed: {detail}")


async def probe_nvidia() -> dict[str, Any]:
    settings = get_settings()
    if not settings.nvidia_api_key:
        return {"ok": False, "configured": False, "reason": "NVIDIA_API_KEY is not set"}
    if not settings.nvidia_model:
        return {"ok": False, "configured": True, "reason": "NVIDIA_MODEL is not set"}
    try:
        provider = NvidiaNimProvider(model=settings.nvidia_model)
        response = await provider.complete(
            [{"role": "user", "content": "Reply with the single word pong."}],
            [],
            temperature=0,
            # Some NIM chat models emit reasoning_content before visible text and
            # can exhaust a tiny max_tokens budget with an empty message.content.
            max_tokens=256,
        )
    except ModelProviderError as exc:
        return {
            "ok": False,
            "configured": True,
            "model": settings.nvidia_model,
            "reason": str(exc),
        }
    content = (response.content or "").strip()
    finish_reason = None
    raw = response.raw if isinstance(response.raw, dict) else {}
    try:
        finish_reason = (((raw.get("choices") or [{}])[0]).get("finish_reason"))
    except Exception:
        finish_reason = None
    payload: dict[str, Any] = {
        "ok": bool(content),
        "configured": True,
        "model": provider.model,
        "base_url": provider.base_url,
        "latency_ms": response.latency_ms,
        "content": content[:200],
        "token_usage": response.token_usage,
    }
    if finish_reason:
        payload["finish_reason"] = finish_reason
    if not content:
        payload["reason"] = (
            "NVIDIA returned an empty completion. Check NVIDIA_MODEL is a chat-capable "
            "catalog id and that the key can access it."
        )
    return payload


def build_provider(provider: str, model: str) -> ModelProvider:
    if provider in {"openai", "openai_compatible"}:
        return OpenAICompatibleProvider(model=model)
    if provider == "anthropic":
        return AnthropicProvider(model=model)
    if provider in {"nvidia", "nvidia_nim"}:
        return NvidiaNimProvider(model=model)
    raise ModelProviderError(f"Unknown model provider: {provider}")
