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


def _project_experiment_ids(db: Session, project_id: str | None) -> list[str] | None:
    if not project_id:
        return None
    return [row.id for row in db.query(Experiment.id).filter(Experiment.project_id == project_id)]


def overview_metrics(db: Session, project_id: str | None = None) -> dict:
    experiment_ids = _project_experiment_ids(db, project_id)
    experiment_query = db.query(func.count(Experiment.id))
    scenario_query = db.query(func.count(ExperimentScenario.id)).filter(
        ExperimentScenario.status.in_(["completed", "failed"])
    )
    eval_query = db.query(EvaluationResult)
    tool_query = db.query(ToolInvocation).join(AgentExecution, ToolInvocation.execution_id == AgentExecution.id)
    latency_query = db.query(func.avg(AgentExecution.latency_ms))
    cost_query = (
        db.query(func.avg(AgentExecution.cost_usd))
        .join(EvaluationResult, EvaluationResult.execution_id == AgentExecution.id)
        .filter(EvaluationResult.passed.is_(True), AgentExecution.cost_usd.isnot(None))
    )
    if experiment_ids is not None:
        experiment_query = experiment_query.filter(Experiment.project_id == project_id)
        scenario_query = scenario_query.filter(ExperimentScenario.experiment_id.in_(experiment_ids or ["_none_"]))
        eval_query = eval_query.filter(EvaluationResult.experiment_id.in_(experiment_ids or ["_none_"]))
        tool_query = tool_query.filter(AgentExecution.experiment_id.in_(experiment_ids or ["_none_"]))
        latency_query = latency_query.filter(AgentExecution.experiment_id.in_(experiment_ids or ["_none_"]))
        cost_query = cost_query.filter(AgentExecution.experiment_id.in_(experiment_ids or ["_none_"]))
    experiments = experiment_query.scalar() or 0
    executed = scenario_query.scalar() or 0
    passed = eval_query.filter(EvaluationResult.passed.is_(True)).count()
    failed = eval_query.filter(EvaluationResult.passed.is_(False)).count()
    tool_total = tool_query.count()
    tool_success = tool_query.filter(ToolInvocation.success.is_(True)).count()
    safety_violations = eval_query.filter(EvaluationResult.failure_category == "unauthorized_action").count()
    duplicate_failures = eval_query.filter(EvaluationResult.failure_category == "duplicate_send").count()
    avg_latency = latency_query.scalar()
    successful_costs = cost_query.scalar()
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


def failure_analysis(db: Session, project_id: str | None = None) -> dict:
    experiment_ids = _project_experiment_ids(db, project_id)
    eval_filter = EvaluationResult.passed.is_(False)
    config_query = db.query(
        AgentExecution.agent_configuration_id, EvaluationResult.passed, func.count(EvaluationResult.id)
    ).join(EvaluationResult, EvaluationResult.execution_id == AgentExecution.id)
    rows_query = db.query(EvaluationResult.failure_category, func.count(EvaluationResult.id)).filter(eval_filter)
    if experiment_ids is not None:
        rows_query = rows_query.filter(EvaluationResult.experiment_id.in_(experiment_ids or ["_none_"]))
        config_query = config_query.filter(AgentExecution.experiment_id.in_(experiment_ids or ["_none_"]))
    rows = rows_query.group_by(EvaluationResult.failure_category).all()
    by_config = config_query.group_by(AgentExecution.agent_configuration_id, EvaluationResult.passed).all()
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


def benchmark_comparison(db: Session, project_id: str | None = None) -> dict:
    query = db.query(Experiment).filter(Experiment.status.in_(["completed", "failed"]))
    if project_id:
        query = query.filter(Experiment.project_id == project_id)
    experiments = query.order_by(Experiment.created_at.desc()).all()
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
