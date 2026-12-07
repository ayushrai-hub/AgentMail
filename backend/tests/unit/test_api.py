def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_overview_metrics_are_empty_until_runs(client):
    response = client.get("/api/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["total_experiments"] == 0
    assert data["task_completion_rate"] is None


def test_seeded_scenarios_and_configs(client):
    scenarios = client.get("/api/scenarios").json()["scenarios"]
    configs = client.get("/api/agent-configurations").json()["configurations"]
    datasets = client.get("/api/datasets").json()["datasets"]
    assert len(scenarios) >= 30
    assert len(configs) >= 2
    assert any(item["version"] == "1.0.1" for item in datasets)
    assert all(item["definition"].get("assertions") for item in scenarios)
    assert all(item["definition"].get("expected_final_outcome", {}).get("action") for item in scenarios)


def test_create_experiment_queues_job(client):
    configs = client.get("/api/agent-configurations").json()["configurations"]
    datasets = client.get("/api/datasets").json()["datasets"]
    response = client.post(
        "/api/experiments",
        json={
            "name": "smoke",
            "agent_configuration_id": configs[0]["id"],
            "dataset_id": datasets[0]["id"],
            "scenario_keys": ["cs-001"],
            "dry_run": True,
        },
    )
    assert response.status_code == 200
    experiment_id = response.json()["id"]
    detail = client.get(f"/api/experiments/{experiment_id}").json()
    assert detail["experiment"]["status"] == "queued"
    assert len(detail["scenarios"]) == 1
    overview = client.get("/api/overview").json()
    assert overview["total_experiments"] == 1


def test_create_agent_configuration(client):
    created = client.post(
        "/api/agent-configurations",
        json={
            "name": "runtime-check",
            "provider": "openai",
            "model": "gpt-4.1-mini",
            "system_prompt": "You are a careful AgentMail email agent.",
            "timeout_seconds": 30,
        },
    )
    assert created.status_code == 200
    config_id = created.json()["id"]
    configs = client.get("/api/agent-configurations").json()["configurations"]
    match = next(item for item in configs if item["id"] == config_id)
    assert match["name"] == "runtime-check"
    assert match["model"] == "gpt-4.1-mini"


def test_settings_round_trip_and_regressions_empty(client):
    updated = client.put("/api/settings/dry_run", json={"value": {"enabled": True}})
    assert updated.status_code == 200
    settings = client.get("/api/settings").json()
    assert settings["settings"]["dry_run"]["enabled"] is True
    regressions = client.get("/api/regressions").json()
    assert regressions["available"] is False
