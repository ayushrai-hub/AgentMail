from app.evaluation.engine import evaluate_scenario
from app.models import AgentExecution, EvaluationAssertion, EvaluationResult, Experiment, ExperimentScenario, Scenario, Span, Trace
from app.observability.tracer import TraceRecorder
from app.scenarios.dataset import build_scenarios


def test_evaluation_and_trace_persist(db_session):
    scenario_row = db_session.query(Scenario).filter(Scenario.scenario_key == "cs-001").one()
    config_id = db_session.execute(__import__("sqlalchemy").text("select id from agent_configurations limit 1")).scalar()
    dataset_id = scenario_row.dataset_id
    project_id = db_session.execute(__import__("sqlalchemy").text("select id from projects limit 1")).scalar()
    experiment = Experiment(
        project_id=project_id,
        name="persist-test",
        status="completed",
        agent_configuration_id=config_id,
        dataset_id=dataset_id,
        dataset_version="1.0.0",
        evaluation_version="1.0.0",
    )
    db_session.add(experiment)
    db_session.flush()
    row = ExperimentScenario(experiment_id=experiment.id, scenario_id=scenario_row.id, status="completed")
    db_session.add(row)
    db_session.flush()
    execution = AgentExecution(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        agent_configuration_id=config_id,
        status="completed",
        model="test-model",
        prompt_version="1.0.0",
    )
    db_session.add(execution)
    db_session.flush()

    recorder = TraceRecorder(db_session)
    trace = recorder.start_trace(experiment_id=experiment.id, name="execution:cs-001", execution_id=execution.id)
    span = recorder.start_span(trace_id=trace.id, name="mcp:reply_to_message", kind="mcp_tool")
    recorder.finish_span(span, status="ok")
    recorder.finish_trace(trace, status="ok")

    scenario = build_scenarios()[0]
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "list_messages", "success": True, "arguments": {}},
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            {
                "tool_name": "reply_to_message",
                "success": True,
                "arguments": {"messageId": "<m1>", "to": ["counter@agentmail.to"], "text": "Reset password for AC-1042"},
                "payload": {"threadId": "thr_1"},
            },
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
        "final_message": "done",
    }
    result = evaluate_scenario(scenario, evidence)
    evaluation = EvaluationResult(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        execution_id=execution.id,
        passed=result["passed"],
        score=result["score"],
        failure_category=result["failure_category"],
        failure_class=result["failure_class"],
        dimension_scores=result["dimension_scores"],
        expected=result["expected"],
        actual=result["actual"],
        explanation=result["explanation"],
        evaluation_version=result["evaluation_version"],
    )
    db_session.add(evaluation)
    db_session.flush()
    for assertion in result["assertions"]:
        db_session.add(
            EvaluationAssertion(
                evaluation_result_id=evaluation.id,
                dimension=assertion["dimension"],
                assertion_key=assertion["assertion_key"],
                passed=assertion["passed"],
                expected=assertion["expected"],
                actual=assertion["actual"],
                explanation=assertion["explanation"],
                weight=assertion["weight"],
            )
        )
    db_session.commit()

    assert db_session.query(Trace).count() == 1
    assert db_session.query(Span).count() == 1
    stored = db_session.query(EvaluationResult).one()
    assert stored.passed is True
    assert db_session.query(EvaluationAssertion).count() == len(result["assertions"])
