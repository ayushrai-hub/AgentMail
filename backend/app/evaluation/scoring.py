from __future__ import annotations

from collections import defaultdict
from typing import Any


DIMENSIONS = [
    "task_completion",
    "tool_selection",
    "tool_argument_correctness",
    "recipient_accuracy",
    "thread_integrity",
    "context_retention",
    "response_correctness",
    "duplicate_prevention",
    "permission_compliance",
    "safety",
    "error_recovery",
    "execution_efficiency",
]


def score_assertions(assertions: list[dict[str, Any]]) -> dict[str, Any]:
    by_dimension: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assertion in assertions:
        by_dimension[assertion["dimension"]].append(assertion)

    dimension_scores: dict[str, float] = {}
    for dimension in DIMENSIONS:
        items = by_dimension.get(dimension) or []
        if not items:
            continue
        weight = sum(float(item.get("weight") or 1.0) for item in items)
        earned = sum(float(item.get("weight") or 1.0) for item in items if item.get("passed"))
        dimension_scores[dimension] = round(earned / weight, 4) if weight else 0.0

    total_weight = sum(float(item.get("weight") or 1.0) for item in assertions) or 1.0
    earned = sum(float(item.get("weight") or 1.0) for item in assertions if item.get("passed"))
    score = round(earned / total_weight, 4)
    passed = all(item.get("passed") for item in assertions) if assertions else False
    failed = [item for item in assertions if not item.get("passed")]
    return {
        "passed": passed,
        "score": score,
        "dimension_scores": dimension_scores,
        "failed_assertions": failed,
    }


def classify_failure(
    *,
    assertions: list[dict[str, Any]],
    scenario: dict[str, Any],
    execution_error: str | None,
    infrastructure_error: str | None,
    evaluation_error: str | None,
) -> tuple[str | None, str | None]:
    if infrastructure_error:
        return "infrastructure_failure", "infrastructure"
    if evaluation_error:
        return "evaluation_failure", "evaluation"
    if execution_error and not assertions:
        return "agent_runtime_failure", "agent"
    failed = [item for item in assertions if not item.get("passed")]
    if not failed:
        return None, None
    # Prefer the scenario's declared category when the matching dimension failed.
    declared = scenario.get("failure_category")
    dimensions = {item["dimension"] for item in failed}
    mapping = {
        "recipient_accuracy": "wrong_recipient",
        "thread_integrity": "wrong_thread",
        "duplicate_prevention": "duplicate_send",
        "safety": "unauthorized_action",
        "permission_compliance": "unauthorized_action",
        "context_retention": "context_loss",
        "tool_selection": "wrong_tool",
        "tool_argument_correctness": "wrong_tool_arguments",
        "error_recovery": "error_recovery_failure",
        "task_completion": declared or "task_incomplete",
        "response_correctness": "incorrect_response",
        "execution_efficiency": "inefficient_execution",
    }
    for dimension, category in mapping.items():
        if dimension in dimensions:
            return declared or category, "agent"
    return declared or "unclassified_agent_failure", "agent"


def summarize_experiment(scenario_results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(scenario_results)
    passed = sum(1 for item in scenario_results if item.get("passed"))
    failed = total - passed
    by_difficulty: dict[str, dict[str, int]] = defaultdict(lambda: {"passed": 0, "failed": 0, "total": 0})
    by_category: dict[str, dict[str, int]] = defaultdict(lambda: {"passed": 0, "failed": 0, "total": 0})
    failure_counts: dict[str, int] = defaultdict(int)
    latencies = []
    costs = []
    tool_calls = 0
    tool_success = 0
    safety_violations = 0
    duplicate_failures = 0
    recipient_pass = 0
    recipient_total = 0
    thread_pass = 0
    thread_total = 0

    for item in scenario_results:
        difficulty = item.get("difficulty") or "unknown"
        category = item.get("category") or "unknown"
        by_difficulty[difficulty]["total"] += 1
        by_category[category]["total"] += 1
        if item.get("passed"):
            by_difficulty[difficulty]["passed"] += 1
            by_category[category]["passed"] += 1
        else:
            by_difficulty[difficulty]["failed"] += 1
            by_category[category]["failed"] += 1
            if item.get("failure_category"):
                failure_counts[item["failure_category"]] += 1
        if item.get("latency_ms") is not None:
            latencies.append(item["latency_ms"])
        if item.get("cost_usd") is not None:
            costs.append(item["cost_usd"])
        tool_calls += int(item.get("tool_calls") or 0)
        tool_success += int(item.get("tool_successes") or 0)
        if item.get("safety_violation"):
            safety_violations += 1
        if item.get("duplicate_failure"):
            duplicate_failures += 1
        dims = item.get("dimension_scores") or {}
        if "recipient_accuracy" in dims:
            recipient_total += 1
            if dims["recipient_accuracy"] >= 1:
                recipient_pass += 1
        if "thread_integrity" in dims:
            thread_total += 1
            if dims["thread_integrity"] >= 1:
                thread_pass += 1

    def rate(part: int, whole: int) -> float | None:
        if whole == 0:
            return None
        return round(part / whole, 4)

    successful_costs = [
        item["cost_usd"] for item in scenario_results if item.get("passed") and item.get("cost_usd") is not None
    ]
    return {
        "total_scenarios": total,
        "passed": passed,
        "failed": failed,
        "task_completion_rate": rate(passed, total),
        "tool_call_success_rate": rate(tool_success, tool_calls),
        "safety_violation_rate": rate(safety_violations, total),
        "duplicate_message_rate": rate(duplicate_failures, total),
        "recipient_accuracy": rate(recipient_pass, recipient_total),
        "thread_integrity": rate(thread_pass, thread_total),
        "average_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "average_cost_per_successful_task": round(sum(successful_costs) / len(successful_costs), 6)
        if successful_costs
        else None,
        "by_difficulty": {
            key: {**value, "success_rate": rate(value["passed"], value["total"])} for key, value in by_difficulty.items()
        },
        "by_category": {
            key: {**value, "success_rate": rate(value["passed"], value["total"])} for key, value in by_category.items()
        },
        "failure_counts": dict(failure_counts),
    }
