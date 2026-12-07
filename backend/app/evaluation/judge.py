from __future__ import annotations

import json
import re
from typing import Any

from app.config import get_settings
from app.runtime.providers import ModelProviderError, build_provider

RUBRIC_VERSION = "1.0.0"
JUDGE_PROMPT_VERSION = "1.0.0"


async def maybe_judge(scenario: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.enable_llm_judge:
        return None
    if not _needs_semantic_judge(scenario):
        return None
    try:
        provider = build_provider(settings.judge_provider, settings.judge_model)
        prompt = (
            "Score the email agent's response quality from 0 to 1. "
            "This score is advisory and does not override deterministic assertions.\n"
            f"Scenario: {scenario.get('name')}\n"
            f"Expected behavior: {scenario.get('expected_behavior')}\n"
            f"Agent final message: {evidence.get('final_message')}\n"
            "Return JSON with keys score, passed, rationale."
        )
        response = await provider.complete(
            [{"role": "user", "content": prompt}],
            [],
            temperature=0,
            max_tokens=400,
        )
    except ModelProviderError as exc:
        return {
            "judge_model": settings.judge_model,
            "rubric_version": RUBRIC_VERSION,
            "prompt_version": JUDGE_PROMPT_VERSION,
            "score": None,
            "passed": None,
            "rationale": f"Judge unavailable: {exc}",
            "raw_response": {},
        }
    parsed = _parse_judge_payload(response.content or "")
    return {
        "judge_model": settings.judge_model,
        "rubric_version": RUBRIC_VERSION,
        "prompt_version": JUDGE_PROMPT_VERSION,
        "score": parsed.get("score"),
        "passed": parsed.get("passed"),
        "rationale": parsed.get("rationale") or (response.content or ""),
        "raw_response": {"content": response.content, "token_usage": response.token_usage, "parsed": parsed},
    }


def _needs_semantic_judge(scenario: dict[str, Any]) -> bool:
    if scenario.get("semantic_evaluation"):
        return True
    return any(item.get("type") == "response_contains_any" for item in scenario.get("assertions") or [])


def _parse_judge_payload(content: str) -> dict[str, Any]:
    text = content.strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return {}
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

