import pytest

from app.evaluation.judge import _needs_semantic_judge, _parse_judge_payload, maybe_judge
from app.scenarios.dataset import build_scenarios


def test_parse_judge_json_object():
    parsed = _parse_judge_payload('{"score": 0.8, "passed": true, "rationale": "clear reply"}')
    assert parsed["score"] == 0.8
    assert parsed["passed"] is True


def test_parse_judge_embedded_json():
    parsed = _parse_judge_payload('notes\n{"score": 0.2, "passed": false, "rationale": "missed context"}\n')
    assert parsed["score"] == 0.2
    assert parsed["passed"] is False


@pytest.mark.asyncio
async def test_judge_disabled_and_skips_non_semantic_scenarios(monkeypatch):
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("ENABLE_LLM_JUDGE", "false")
    get_settings.cache_clear()
    scenario = next(item for item in build_scenarios() if item["id"] == "cs-001")
    assert _needs_semantic_judge(scenario) is True
    assert await maybe_judge(scenario, {"final_message": "reset password"}) is None

    get_settings.cache_clear()
    monkeypatch.setenv("ENABLE_LLM_JUDGE", "true")
    get_settings.cache_clear()
    non_semantic = {"id": "x", "assertions": [{"type": "max_outbound", "count": 1}]}
    assert _needs_semantic_judge(non_semantic) is False
    assert await maybe_judge(non_semantic, {"final_message": "ok"}) is None
    get_settings.cache_clear()
    monkeypatch.delenv("ENABLE_LLM_JUDGE", raising=False)
    get_settings.cache_clear()

