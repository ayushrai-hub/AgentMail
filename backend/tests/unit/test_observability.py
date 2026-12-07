from app.api.metrics import benchmark_comparison, overview_metrics
from app.models import AgentExecution, EvaluationResult, Experiment, ExperimentScenario, Scenario, Span, Trace
from app.worker.runner import _fail_unfinished_scenarios, backfill_missing_execution_traces
from app.observability.tracer import TraceRecorder


def _queued_experiment(db_session, name: str = "infra-fail"):
    scenario_row = db_session.query(Scenario).filter(Scenario.scenario_key == "cs-001").one()
    config_id = db_session.execute(__import__("sqlalchemy").text("select id from agent_configurations limit 1")).scalar()
    project_id = db_session.execute(__import__("sqlalchemy").text("select id from projects limit 1")).scalar()
    experiment = Experiment(
        project_id=project_id,
        name=name,
        status="failed",
        agent_configuration_id=config_id,
        dataset_id=scenario_row.dataset_id,
        dataset_version="1.0.0",
        evaluation_version="1.0.0",
        summary={"task_completion_rate": 0.0, "passed": 0, "failed": 1},
    )
    db_session.add(experiment)
    db_session.flush()
    row = ExperimentScenario(experiment_id=experiment.id, scenario_id=scenario_row.id, status="queued")
    db_session.add(row)
    db_session.flush()
    return experiment, row


def test_infrastructure_failure_persists_inspectable_trace(db_session):
    experiment, row = _queued_experiment(db_session)
    recorder = TraceRecorder(db_session)
    _fail_unfinished_scenarios(
        db_session,
        experiment,
        "AGENTMAIL_API_KEY is not set. MCP authentication cannot proceed.",
        "infrastructure",
        recorder,
    )
    db_session.commit()

    execution = db_session.query(AgentExecution).filter(AgentExecution.experiment_scenario_id == row.id).one()
    trace = db_session.query(Trace).filter(Trace.execution_id == execution.id).one()
    evaluation = db_session.query(EvaluationResult).filter(EvaluationResult.execution_id == execution.id).one()
    assert trace.status == "error"
    assert db_session.query(Span).filter(Span.trace_id == trace.id).count() >= 2
    assert evaluation.passed is False
    assert evaluation.failure_class == "infrastructure"
    assert overview_metrics(db_session)["failed_tasks"] == 1
    comparison = benchmark_comparison(db_session)
    assert any(item["experiment_id"] == experiment.id for item in comparison["experiments"])


def test_backfill_creates_missing_execution_traces(db_session):
    experiment, row = _queued_experiment(db_session, name="needs-backfill")
    row.status = "failed"
    row.outcome = "failed"
    execution = AgentExecution(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        agent_configuration_id=experiment.agent_configuration_id,
        status="failed",
        model="unavailable",
        prompt_version="unavailable",
        error_message="missing trace",
        failure_class="infrastructure",
    )
    db_session.add(execution)
    db_session.commit()
    created = backfill_missing_execution_traces(db_session)
    assert created >= 1
    assert db_session.query(Trace).filter(Trace.execution_id == execution.id).count() == 1
    db_session.refresh(experiment)
    assert experiment.summary.get("total_scenarios") == 1
