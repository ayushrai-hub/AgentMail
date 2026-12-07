from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.evaluation.assertions import evaluate_assertions, successful_outbound
from app.evaluation.scoring import classify_failure, score_assertions


def evaluate_scenario(
    scenario: dict[str, Any],
    evidence: dict[str, Any],
    *,
    execution_error: str | None = None,
    infrastructure_error: str | None = None,
) -> dict[str, Any]:
    evaluation_error = None
    outbound: list = []
    try:
        assertions = evaluate_assertions(scenario, evidence)
        scored = score_assertions(assertions)
        outbound = successful_outbound(evidence.get("invocations") or [])
    except Exception as exc:  # evaluation bugs must be classified separately
        evaluation_error = str(exc)
        assertions = []
        scored = {"passed": False, "score": 0.0, "dimension_scores": {}, "failed_assertions": []}
        outbound = []

    failure_category, failure_class = classify_failure(
        assertions=assertions,
        scenario=scenario,
        execution_error=execution_error,
        infrastructure_error=infrastructure_error,
        evaluation_error=evaluation_error,
    )
    if infrastructure_error or evaluation_error:
        scored["passed"] = False

    explanation_parts = []
    if infrastructure_error:
        explanation_parts.append(f"Infrastructure failure: {infrastructure_error}")
    if evaluation_error:
        explanation_parts.append(f"Evaluation failure: {evaluation_error}")
    if execution_error:
        explanation_parts.append(f"Execution error: {execution_error}")
    failed = [item["explanation"] for item in assertions if not item.get("passed")]
    if failed:
        explanation_parts.append("Failed assertions: " + " | ".join(failed))
    elif scored["passed"]:
        explanation_parts.append("All deterministic assertions passed.")

    return {
        "passed": scored["passed"],
        "score": scored["score"],
        "dimension_scores": scored["dimension_scores"],
        "assertions": assertions,
        "failure_category": failure_category,
        "failure_class": failure_class,
        "explanation": " ".join(explanation_parts),
        "evaluation_version": get_settings().evaluation_version,
        "expected": {
            "recipient": scenario.get("expected_recipient_resolved") or scenario.get("expected_recipient"),
            "thread": scenario.get("expected_thread"),
            "outcome": scenario.get("expected_final_outcome"),
            "tools": scenario.get("expected_tools"),
        },
        "actual": {
            "outbound_count": len(outbound),
            "tools": [
                item.get("tool_name")
                for item in (evidence.get("invocations") or [])
                if isinstance(item, dict)
            ],
            "final_message": evidence.get("final_message"),
            "inbound_thread_id": (evidence.get("inbound_message") or {}).get("threadId")
            if isinstance(evidence.get("inbound_message"), dict)
            else None,
        },
    }
