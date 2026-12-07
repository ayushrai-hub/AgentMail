from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    AgentConfiguration,
    AgentExecution,
    EvaluationResult,
    Experiment,
    ExperimentScenario,
    ToolInvocation,
)


def overview_metrics(db: Session) -> dict:
    experiments = db.query(func.count(Experiment.id)).scalar() or 0
    executed = (
        db.query(func.count(ExperimentScenario.id))
        .filter(ExperimentScenario.status.in_(["completed", "failed"]))
        .scalar()
        or 0
    )
    passed = (
        db.query(func.count(EvaluationResult.id)).filter(EvaluationResult.passed.is_(True)).scalar() or 0
    )
    failed = (
        db.query(func.count(EvaluationResult.id)).filter(EvaluationResult.passed.is_(False)).scalar() or 0
    )
    tool_total = db.query(func.count(ToolInvocation.id)).scalar() or 0
    tool_success = db.query(func.count(ToolInvocation.id)).filter(ToolInvocation.success.is_(True)).scalar() or 0
    safety_violations = (
        db.query(func.count(EvaluationResult.id))
        .filter(EvaluationResult.failure_category == "unauthorized_action")
        .scalar()
        or 0
    )
    duplicate_failures = (
        db.query(func.count(EvaluationResult.id))
        .filter(EvaluationResult.failure_category == "duplicate_send")
        .scalar()
        or 0
    )
    avg_latency = db.query(func.avg(AgentExecution.latency_ms)).scalar()
    successful_costs = (
        db.query(func.avg(AgentExecution.cost_usd))
        .join(EvaluationResult, EvaluationResult.execution_id == AgentExecution.id)
        .filter(EvaluationResult.passed.is_(True), AgentExecution.cost_usd.isnot(None))
        .scalar()
    )
    evaluated = passed + failed

    def rate(part: int, whole: int):
        if whole == 0:
            return None
        return round(part / whole, 4)

    return {
        "total_experiments": experiments,
        "total_scenarios_executed": executed,
        "successful_tasks": passed,
        "failed_tasks": failed,
        "task_completion_rate": rate(passed, evaluated),
        "tool_call_success_rate": rate(tool_success, tool_total),
        "safety_violation_rate": rate(safety_violations, evaluated),
        "duplicate_message_rate": rate(duplicate_failures, evaluated),
        "average_execution_latency_ms": round(float(avg_latency), 2) if avg_latency is not None else None,
        "average_cost_per_successful_task": round(float(successful_costs), 6) if successful_costs is not None else None,
    }


def failure_analysis(db: Session) -> dict:
    rows = (
        db.query(EvaluationResult.failure_category, func.count(EvaluationResult.id))
        .filter(EvaluationResult.passed.is_(False))
        .group_by(EvaluationResult.failure_category)
        .all()
    )
    by_config = (
        db.query(AgentExecution.agent_configuration_id, EvaluationResult.passed, func.count(EvaluationResult.id))
        .join(EvaluationResult, EvaluationResult.execution_id == AgentExecution.id)
        .group_by(AgentExecution.agent_configuration_id, EvaluationResult.passed)
        .all()
    )
    config_stats: dict[str, dict] = {}
    for config_id, passed, count in by_config:
        config = db.get(AgentConfiguration, config_id)
        bucket = config_stats.setdefault(
            config_id,
            {
                "passed": 0,
                "failed": 0,
                "name": config.name if config else config_id,
                "model": config.model if config else None,
            },
        )
        if passed:
            bucket["passed"] += count
        else:
            bucket["failed"] += count
    return {
        "by_category": [{"category": category or "unclassified", "count": count} for category, count in rows],
        "by_configuration": [
            {"agent_configuration_id": key, **value} for key, value in config_stats.items()
        ],
    }


def benchmark_comparison(db: Session) -> dict:
    experiments = (
        db.query(Experiment)
        .filter(Experiment.status.in_(["completed", "failed"]))
        .order_by(Experiment.created_at.desc())
        .all()
    )
    items = []
    for experiment in experiments:
        summary = experiment.summary or {}
        if not summary:
            continue
        config = db.get(AgentConfiguration, experiment.agent_configuration_id)
        items.append(
            {
                "experiment_id": experiment.id,
                "name": experiment.name,
                "status": experiment.status,
                "model": config.model if config else None,
                "configuration_name": config.name if config else None,
                "prompt_version": (experiment.execution_settings or {}).get("prompt_version"),
                "agent_configuration_id": experiment.agent_configuration_id,
                "dataset_version": experiment.dataset_version,
                "evaluation_version": experiment.evaluation_version,
                "task_completion_rate": summary.get("task_completion_rate"),
                "recipient_accuracy": summary.get("recipient_accuracy"),
                "thread_integrity": summary.get("thread_integrity"),
                "safety_violation_rate": summary.get("safety_violation_rate"),
                "duplicate_message_rate": summary.get("duplicate_message_rate"),
                "average_latency_ms": summary.get("average_latency_ms"),
                "average_cost_per_successful_task": summary.get("average_cost_per_successful_task"),
                "by_difficulty": summary.get("by_difficulty"),
                "by_category": summary.get("by_category"),
            }
        )
    return {"experiments": items}
