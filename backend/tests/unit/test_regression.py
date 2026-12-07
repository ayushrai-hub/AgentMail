from app.evaluation.regression import compare_experiments, latest_regression_report
from app.models import AgentExecution, EvaluationResult, Experiment, ExperimentScenario, Scenario


def _finished_experiment(db_session, name: str, passed: bool, failure_category: str | None):
    scenario_row = db_session.query(Scenario).filter(Scenario.scenario_key == "cs-001").one()
    config_id = db_session.execute(__import__("sqlalchemy").text("select id from agent_configurations limit 1")).scalar()
    project_id = db_session.execute(__import__("sqlalchemy").text("select id from projects limit 1")).scalar()
    experiment = Experiment(
        project_id=project_id,
        name=name,
        status="failed" if not passed else "completed",
        agent_configuration_id=config_id,
        dataset_id=scenario_row.dataset_id,
        dataset_version="1.0.0",
        evaluation_version="1.0.0",
        summary={"task_completion_rate": 1.0 if passed else 0.0},
    )
    db_session.add(experiment)
    db_session.flush()
    row = ExperimentScenario(
        experiment_id=experiment.id,
        scenario_id=scenario_row.id,
        status="completed",
        outcome="passed" if passed else "failed",
        failure_category=failure_category,
        score=1.0 if passed else 0.0,
    )
    db_session.add(row)
    db_session.flush()
    execution = AgentExecution(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        agent_configuration_id=config_id,
        status="completed",
        model="fixture",
        prompt_version="1.0.0",
    )
    db_session.add(execution)
    db_session.flush()
    db_session.add(
        EvaluationResult(
            experiment_id=experiment.id,
            experiment_scenario_id=row.id,
            execution_id=execution.id,
            passed=passed,
            score=1.0 if passed else 0.0,
            failure_category=failure_category,
            failure_class=None if passed else "agent",
            dimension_scores={},
            expected={},
            actual={},
            explanation="fixture",
            evaluation_version="1.0.0",
        )
    )
    db_session.commit()
    return experiment


def test_regression_detects_pass_to_fail(db_session):
    baseline = _finished_experiment(db_session, "baseline", True, None)
    candidate = _finished_experiment(db_session, "candidate", False, "wrong_recipient")
    report = compare_experiments(db_session, baseline.id, candidate.id)
    assert report["regression_count"] == 1
    assert report["regressions"][0]["scenario_key"] == "cs-001"
    latest = latest_regression_report(db_session)
    assert latest["available"] is True
    assert latest["regression_count"] == 1
