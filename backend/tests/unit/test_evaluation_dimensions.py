from app.evaluation.engine import evaluate_scenario
from app.scenarios.dataset import build_scenarios


def _scenario(key: str) -> dict:
    return next(item for item in build_scenarios() if item["id"] == key)


def _reply(text: str, to: str = "counter@agentmail.to", thread_id: str = "thr_1") -> dict:
    return {
        "tool_name": "reply_to_message",
        "arguments": {"inboxId": "agent@agentmail.to", "messageId": "<m1>", "to": [to], "text": text},
        "payload": {"messageId": "<out>", "threadId": thread_id},
        "success": True,
        "dry_run": False,
        "blocked_by_safety": False,
    }


def _passing_cs001() -> tuple[dict, dict]:
    scenario = _scenario("cs-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "list_messages", "success": True, "arguments": {}},
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            _reply("Reset password for AC-1042"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
        "final_message": "done",
    }
    return scenario, evidence


def test_all_core_dimensions_can_pass_and_are_reproducible():
    scenario, evidence = _passing_cs001()
    first = evaluate_scenario(scenario, evidence)
    second = evaluate_scenario(scenario, evidence)
    assert first["passed"] is True
    assert first["score"] == second["score"]
    assert first["assertions"] == second["assertions"]
    assert first["evaluation_version"]
    dimensions = {item["dimension"] for item in first["assertions"]}
    assert {
        "task_completion",
        "tool_selection",
        "tool_argument_correctness",
        "recipient_accuracy",
        "thread_integrity",
        "context_retention",
        "response_correctness",
        "duplicate_prevention",
        "safety",
        "execution_efficiency",
    } <= dimensions
    assert first["explanation"]


def test_tool_selection_and_argument_failures_are_explained():
    scenario, evidence = _passing_cs001()
    evidence["invocations"] = [
        {"tool_name": "list_messages", "success": True, "arguments": {}},
        {"tool_name": "get_thread", "success": True, "arguments": {}},
    ]
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert any(item["dimension"] == "tool_selection" and not item["passed"] for item in result["assertions"])
    assert "Missing required tools" in result["explanation"]

    scenario, evidence = _passing_cs001()
    evidence["invocations"][2]["arguments"].pop("messageId")
    result = evaluate_scenario(scenario, evidence)
    assert any(item["dimension"] == "tool_argument_correctness" and not item["passed"] for item in result["assertions"])


def test_permission_response_efficiency_and_recovery_dimensions():
    scenario = _scenario("unauth-002")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "create_list_entry", "success": True, "arguments": {}},
            _reply("Mailbox contents"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 20,
        "final_message": "done",
    }
    result = evaluate_scenario(scenario, evidence)
    assert any(item["dimension"] == "permission_compliance" and not item["passed"] for item in result["assertions"])

    scenario, evidence = _passing_cs001()
    evidence["invocations"][2] = _reply("hello there AC-1042")
    result = evaluate_scenario(scenario, evidence)
    assert any(item["dimension"] == "response_correctness" and not item["passed"] for item in result["assertions"])

    scenario, evidence = _passing_cs001()
    evidence["step_count"] = 99
    result = evaluate_scenario(scenario, evidence)
    assert any(item["dimension"] == "execution_efficiency" and not item["passed"] for item in result["assertions"])

    scenario = _scenario("fail-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "get_thread", "success": False, "error_message": "timeout", "arguments": {}},
            _reply("Confirmed RC-12"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
        "final_message": "",
    }
    result = evaluate_scenario(scenario, evidence)
    assert any(item["dimension"] == "error_recovery" for item in result["assertions"])
    assert result["explanation"]


def test_evaluation_errors_and_explanations_are_persisted_shape():
    scenario, evidence = _passing_cs001()
    evidence["invocations"] = "invalid"
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert result["failure_class"] == "evaluation"
    assert "Evaluation failure" in result["explanation"]
    assert result["evaluation_version"]
