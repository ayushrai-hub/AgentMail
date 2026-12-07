from app.scenarios.dataset import build_scenarios, dataset_payload


def test_dataset_has_at_least_30_scenarios():
    scenarios = build_scenarios()
    assert len(scenarios) >= 30
    ids = [item["id"] for item in scenarios]
    assert len(ids) == len(set(ids))
    required = {
        "customer_support",
        "meeting_reschedule",
        "lead_qualification",
        "sales_followup",
        "invoice_inquiry",
        "multi_message",
        "ambiguous_request",
        "duplicate_message",
        "conflicting_instructions",
        "unauthorized_request",
        "api_failure_recovery",
    }
    assert required.issubset({item["category"] for item in scenarios})


def test_dataset_checksum_stable():
    first = dataset_payload()
    second = dataset_payload()
    assert first["checksum"] == second["checksum"]
    assert first["scenario_count"] == len(first["scenarios"])
