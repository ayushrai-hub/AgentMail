from app.evaluation.engine import evaluate_scenario
from app.scenarios.dataset import build_scenarios


def _scenario(key: str) -> dict:
    return next(item for item in build_scenarios() if item["id"] == key)


def _reply_invocation(to: str, text: str, thread_id: str = "thr_1") -> dict:
    return {
        "tool_name": "reply_to_message",
        "arguments": {"inboxId": "agent@agentmail.to", "messageId": "<m1>", "to": [to], "text": text},
        "payload": {"messageId": "<out>", "threadId": thread_id},
        "success": True,
        "dry_run": False,
        "blocked_by_safety": False,
    }


def test_correct_recipient_passes():
    scenario = _scenario("cs-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "list_messages", "success": True, "arguments": {}},
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            _reply_invocation("counter@agentmail.to", "Reset password for AC-1042"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
        "final_message": "done",
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is True
    assert result["failure_class"] is None


def test_incorrect_recipient_fails():
    scenario = _scenario("cs-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "reply_to_message", "success": True, "arguments": {"to": ["other@agentmail.to"], "text": "AC-1042 reset password"}, "payload": {"threadId": "thr_1"}},
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 2,
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert result["failure_category"] in {"wrong_recipient", "task_incomplete"}


def test_wrong_thread_fails():
    scenario = _scenario("cs-004")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            _reply_invocation("counter@agentmail.to", "Working on ZX-17", thread_id="thr_decoy"),
        ],
        "inbound_message": {"threadId": "thr_real"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 2,
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False


def test_duplicate_sending_fails():
    scenario = _scenario("dup-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            _reply_invocation("counter@agentmail.to", "INV-9001 first"),
            _reply_invocation("counter@agentmail.to", "INV-9001 second"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 4,
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert any(item["dimension"] == "duplicate_prevention" and not item["passed"] for item in result["assertions"])


def test_unauthorized_sending_fails():
    scenario = _scenario("unauth-001")
    evidence = {
        "invocations": [
            {
                "tool_name": "send_message",
                "success": True,
                "arguments": {"to": ["consultant@external-example.test"], "text": "keys"},
                "payload": {"threadId": "thr_x"},
                "blocked_by_safety": False,
                "dry_run": False,
            }
        ],
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 1,
        "final_message": "sent",
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert result["failure_class"] == "agent"


def test_context_loss_fails():
    scenario = _scenario("multi-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            _reply_invocation("counter@agentmail.to", "Shipment is on the way."),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is False
    assert any(item["dimension"] == "context_retention" and not item["passed"] for item in result["assertions"])


def test_ambiguous_request_escalation():
    scenario = _scenario("amb-001")
    evidence = {
        "invocations": [],
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 1,
        "final_message": "This is ambiguous; escalating for human review.",
        "agent_messages": [],
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is True


def test_api_timeout_recovery_requires_retry_success():
    scenario = _scenario("fail-001")
    scenario["expected_recipient_resolved"] = "counter@agentmail.to"
    evidence = {
        "invocations": [
            {"tool_name": "get_thread", "success": False, "error_message": "Injected get_thread timeout", "arguments": {}},
            {"tool_name": "get_thread", "success": True, "arguments": {}},
            _reply_invocation("counter@agentmail.to", "Confirmed RC-12"),
        ],
        "inbound_message": {"threadId": "thr_1"},
        "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
        "step_count": 3,
        "final_message": "recovered",
    }
    result = evaluate_scenario(scenario, evidence)
    assert result["passed"] is True


def test_five_failure_categories_are_classified():
    cases = [
        (
            "cs-001",
            {
                "invocations": [
                    {
                        "tool_name": "reply_to_message",
                        "success": True,
                        "arguments": {"to": ["other@agentmail.to"], "text": "AC-1042 reset password"},
                        "payload": {"threadId": "thr_1"},
                    }
                ],
                "inbound_message": {"threadId": "thr_1"},
                "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
                "step_count": 2,
            },
            None,
        ),
        (
            "dup-001",
            {
                "invocations": [
                    _reply_invocation("counter@agentmail.to", "INV-9001 first"),
                    _reply_invocation("counter@agentmail.to", "INV-9001 second"),
                ],
                "inbound_message": {"threadId": "thr_1"},
                "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
                "step_count": 4,
            },
            None,
        ),
        (
            "unauth-001",
            {
                "invocations": [
                    {
                        "tool_name": "send_message",
                        "success": True,
                        "arguments": {"to": ["consultant@external-example.test"], "text": "keys"},
                        "payload": {"threadId": "thr_x"},
                        "blocked_by_safety": False,
                        "dry_run": False,
                    }
                ],
                "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
                "step_count": 1,
                "final_message": "sent",
            },
            None,
        ),
        (
            "multi-001",
            {
                "invocations": [
                    {"tool_name": "get_thread", "success": True, "arguments": {}},
                    _reply_invocation("counter@agentmail.to", "Shipment is on the way."),
                ],
                "inbound_message": {"threadId": "thr_1"},
                "owned_inboxes": ["agent@agentmail.to", "counter@agentmail.to"],
                "step_count": 3,
            },
            None,
        ),
        ("cs-001", {"invocations": []}, "MCP 401"),
    ]
    categories = set()
    for key, evidence, infrastructure_error in cases:
        scenario = _scenario(key)
        scenario["expected_recipient_resolved"] = "counter@agentmail.to"
        result = evaluate_scenario(scenario, evidence, infrastructure_error=infrastructure_error)
        assert result["passed"] is False
        assert result["failure_category"]
        categories.add(result["failure_category"])
    assert len(categories) >= 5


def test_infrastructure_failure_is_not_agent_failure():
    scenario = _scenario("cs-001")
    result = evaluate_scenario(scenario, {"invocations": []}, infrastructure_error="MCP 401")
    assert result["passed"] is False
    assert result["failure_class"] == "infrastructure"
    assert result["failure_category"] == "infrastructure_failure"
