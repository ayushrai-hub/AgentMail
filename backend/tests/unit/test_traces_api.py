from app.models import AgentExecution, Experiment, ExperimentScenario, Scenario, ToolInvocation, Trace
from app.observability.tracer import TraceRecorder
from app.redaction import redact


def _trace_fixture(db_session):
    scenario_row = db_session.query(Scenario).filter(Scenario.scenario_key == "cs-001").one()
    config_id = db_session.execute(__import__("sqlalchemy").text("select id from agent_configurations limit 1")).scalar()
    project_id = db_session.execute(__import__("sqlalchemy").text("select id from projects limit 1")).scalar()
    experiment = Experiment(
        project_id=project_id,
        name="trace-filter",
        status="failed",
        agent_configuration_id=config_id,
        dataset_id=scenario_row.dataset_id,
        dataset_version="1.0.1",
        evaluation_version="1.0.0",
    )
    db_session.add(experiment)
    db_session.flush()
    row = ExperimentScenario(experiment_id=experiment.id, scenario_id=scenario_row.id, status="failed")
    db_session.add(row)
    db_session.flush()
    execution = AgentExecution(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        agent_configuration_id=config_id,
        status="failed",
        model="test-model",
        prompt_version="1.0.0",
        failure_class="agent",
        error_message="agent failed",
    )
    db_session.add(execution)
    db_session.flush()
    recorder = TraceRecorder(db_session)
    ok_trace = recorder.start_trace(
        experiment_id=experiment.id,
        experiment_scenario_id=row.id,
        execution_id=execution.id,
        name="execution:cs-001",
    )
    parent = recorder.start_span(trace_id=ok_trace.id, name="agent_execution", kind="agent")
    child = recorder.start_span(
        trace_id=ok_trace.id,
        name="mcp:reply_to_message",
        kind="mcp_tool",
        parent_span_id=parent.id,
        attributes={"arguments": {"api_key": "am_us_should_redact", "text": "hello"}},
    )
    recorder.finish_span(child, status="error", error_message="timeout", attributes={"retry_count": 1, "latency_ms": 12})
    recorder.finish_span(parent, status="error", error_message="agent failed")
    recorder.finish_trace(ok_trace, status="error")
    db_session.add(
        ToolInvocation(
            execution_id=execution.id,
            span_id=child.id,
            tool_name="reply_to_message",
            arguments=redact({"api_key": "am_us_should_redact", "messageId": "<m1>"}),
            response=redact({"token": "secret-token", "ok": False}),
            success=False,
            retry_count=1,
            latency_ms=12,
            error_message="timeout",
        )
    )
    failed_trace = recorder.start_trace(
        experiment_id=experiment.id,
        name="experiment",
        attributes={"authorization": "Bearer am_us_should_redact"},
    )
    recorder.finish_trace(failed_trace, status="error", attributes={"error": "infrastructure"})
    db_session.commit()
    return experiment, execution, ok_trace, failed_trace, parent, child


def test_trace_filters_redaction_and_parent_child_spans(client, db_session):
    experiment, execution, ok_trace, failed_trace, parent, child = _trace_fixture(db_session)
    listed = client.get(f"/api/traces?experiment_id={experiment.id}&status=error&name=execution").json()["traces"]
    assert len(listed) == 1
    assert listed[0]["id"] == ok_trace.id
    by_execution = client.get(f"/api/traces?execution_id={execution.id}").json()["traces"]
    assert len(by_execution) == 1

    detail = client.get(f"/api/traces/{ok_trace.id}").json()
    assert detail["trace"]["experiment_id"] == experiment.id
    spans = {item["id"]: item for item in detail["spans"]}
    assert spans[child.id]["parent_span_id"] == parent.id
    assert spans[child.id]["error_message"] == "timeout"
    assert spans[child.id]["attributes"]["arguments"]["api_key"] == "[REDACTED]"
    invocation = detail["tool_invocations"][0]
    assert invocation["arguments"]["api_key"] == "[REDACTED]"
    assert invocation["response"]["token"] == "[REDACTED]"
    assert invocation["retry_count"] == 1
    assert invocation["started_at"]

    failed = client.get(f"/api/traces/{failed_trace.id}").json()
    assert failed["trace"]["status"] == "error"
    assert failed["trace"]["attributes"]["authorization"] == "[REDACTED]"
    assert failed["trace"]["completed_at"]
