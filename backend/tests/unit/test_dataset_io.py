from app.scenarios.dataset import build_scenarios, dataset_payload
from app.scenarios.io import ScenarioDatasetError, detect_duplicates, validate_dataset


def test_dataset_schema_difficulty_history_and_outcomes():
    payload = dataset_payload()
    validated = validate_dataset(payload)
    assert validated["scenario_count"] >= 30
    assert validated["duplicates"] == []
    difficulties = {item["difficulty"] for item in payload["scenarios"]}
    assert difficulties <= {"easy", "medium", "hard"}
    assert any(item["conversation_history"] for item in payload["scenarios"])
    for item in payload["scenarios"]:
        assert item["expected_final_outcome"]["action"]
        assert item["assertions"]
        assert isinstance(item["conversation_history"], list)


def test_duplicate_ids_and_content_are_detected():
    scenarios = build_scenarios()
    clone = dict(scenarios[0])
    duplicates = detect_duplicates(scenarios + [clone])
    assert any(item["kind"] == "id" for item in duplicates)
    try:
        validate_dataset({"name": "email-agent-reliability", "version": "9.9.9", "scenarios": scenarios + [clone]})
        raise AssertionError("duplicate dataset should fail validation")
    except ScenarioDatasetError as exc:
        assert "Duplicate scenarios detected" in str(exc)


def test_dataset_export_and_import_round_trip(client):
    exported = client.get("/api/datasets/export").json()
    assert exported["scenario_count"] >= 30
    duplicates = client.get("/api/datasets/duplicates").json()
    assert duplicates["duplicate_count"] == 0

    imported = client.post(
        "/api/datasets/import",
        json={
            "name": "imported-reliability",
            "version": "0.0.1",
            "description": "Imported copy",
            "scenarios": exported["scenarios"],
        },
    )
    assert imported.status_code == 200
    body = imported.json()
    assert body["imported"] is True
    datasets = client.get("/api/datasets").json()["datasets"]
    assert any(item["name"] == "imported-reliability" and item["version"] == "0.0.1" for item in datasets)

    again = client.post(
        "/api/datasets/import",
        json={
            "name": "imported-reliability",
            "version": "0.0.1",
            "description": "Imported copy",
            "scenarios": exported["scenarios"],
        },
    )
    assert again.status_code == 200
    assert again.json()["imported"] is False

    duplicate_payload = {
        "name": "imported-reliability-dup",
        "version": "0.0.2",
        "scenarios": exported["scenarios"] + [exported["scenarios"][0]],
    }
    rejected = client.post("/api/datasets/import", json=duplicate_payload)
    assert rejected.status_code == 400
    assert "Duplicate scenarios detected" in rejected.json()["detail"]
