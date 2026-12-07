import os
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from app.models import Experiment, Project, Scenario, ScenarioDataset, User


def test_unique_dataset_scenario_constraint(db_session):
    scenario = db_session.query(Scenario).filter(Scenario.scenario_key == "cs-001").one()
    db_session.add(
        Scenario(
            dataset_id=scenario.dataset_id,
            scenario_key="cs-001",
            name="dup",
            description="dup",
            difficulty="easy",
            category="customer_support",
            failure_category="task_incomplete",
            definition=scenario.definition,
        )
    )
    try:
        db_session.commit()
        raise AssertionError("duplicate scenario key should fail")
    except IntegrityError:
        db_session.rollback()


def test_foreign_key_rejects_unknown_project_dataset(db_session):
    db_session.add(
        ScenarioDataset(
            project_id="missing-project",
            name="orphan",
            version="0.0.1",
            description="",
            scenario_count=0,
            checksum="x",
        )
    )
    try:
        db_session.commit()
        raise AssertionError("orphan dataset should fail foreign key")
    except IntegrityError:
        db_session.rollback()


def test_project_isolation_hides_other_project_experiments(client, db_session):
    user = db_session.query(User).first()
    other = Project(owner_id=user.id, name="Other", slug="other-lab", description="isolated")
    db_session.add(other)
    db_session.flush()
    default_project = db_session.query(Project).filter(Project.slug == "default").one()
    dataset = db_session.query(ScenarioDataset).filter(ScenarioDataset.project_id == default_project.id).first()
    config_id = db_session.execute(__import__("sqlalchemy").text("select id from agent_configurations limit 1")).scalar()
    hidden = Experiment(
        project_id=other.id,
        name="hidden-run",
        status="failed",
        agent_configuration_id=config_id,
        dataset_id=dataset.id,
        dataset_version=dataset.version,
        evaluation_version="1.0.0",
        summary={"task_completion_rate": 0.0},
    )
    db_session.add(hidden)
    db_session.commit()

    listed = client.get("/api/experiments").json()["experiments"]
    assert all(item["id"] != hidden.id for item in listed)
    missing = client.get(f"/api/experiments/{hidden.id}")
    assert missing.status_code == 404
    overview = client.get("/api/overview").json()
    assert overview["total_experiments"] == 0


def test_lab_token_is_enforced_when_configured(client, monkeypatch):
    from app.config import get_settings

    try:
        get_settings.cache_clear()
        monkeypatch.setenv("LAB_API_TOKEN", "lab-test-token")
        get_settings.cache_clear()
        denied = client.get("/api/overview")
        assert denied.status_code == 401
        allowed = client.get("/api/overview", headers={"Authorization": "Bearer lab-test-token"})
        assert allowed.status_code == 200
        health = client.get("/health")
        assert health.status_code == 200
    finally:
        get_settings.cache_clear()
        monkeypatch.delenv("LAB_API_TOKEN", raising=False)
        get_settings.cache_clear()


def test_external_send_requires_human_approval(client):
    denied = client.put("/api/settings/allow_external_send", json={"value": {"enabled": True}})
    assert denied.status_code == 400
    allowed = client.put(
        "/api/settings/allow_external_send",
        json={"value": {"enabled": True, "approved_by": "lab-operator"}},
    )
    assert allowed.status_code == 200
    logs = client.get("/api/audit-logs").json()["audit_logs"]
    assert any(item["action"] == "setting:allow_external_send" for item in logs)


def test_alembic_upgrade_and_rollback_on_scratch_database():
    db_name = "agentmail_lab_migrate_test"
    env = os.environ.copy()
    env["PATH"] = ":".join(
        [
            str(Path(sys.executable).parent),
            "/opt/homebrew/opt/postgresql@16/bin",
            env.get("PATH", ""),
        ]
    )
    env["DATABASE_URL"] = f"postgresql+psycopg://localhost:5432/{db_name}"
    dropdb = shutil.which("dropdb", path=env["PATH"]) or "dropdb"
    createdb = shutil.which("createdb", path=env["PATH"]) or "createdb"
    psql = shutil.which("psql", path=env["PATH"]) or "psql"
    alembic = shutil.which("alembic", path=env["PATH"]) or str(Path(sys.executable).parent / "alembic")
    subprocess.run([dropdb, "--if-exists", db_name], check=False, capture_output=True, env=env)
    created = subprocess.run([createdb, db_name], capture_output=True, text=True, env=env)
    if created.returncode != 0:
        raise AssertionError(created.stderr or created.stdout)
    backend = Path(__file__).resolve().parents[2]
    try:
        upgrade = subprocess.run(
            [alembic, "upgrade", "head"],
            cwd=backend,
            env=env,
            capture_output=True,
            text=True,
        )
        assert upgrade.returncode == 0, upgrade.stderr
        tables = subprocess.run(
            [psql, "-d", db_name, "-tAc", "select count(*) from pg_tables where schemaname='public' and tablename <> 'alembic_version'"],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        assert int(tables.stdout.strip()) == 19
        downgrade = subprocess.run(
            [alembic, "downgrade", "base"],
            cwd=backend,
            env=env,
            capture_output=True,
            text=True,
        )
        assert downgrade.returncode == 0, downgrade.stderr
        remaining = subprocess.run(
            [psql, "-d", db_name, "-tAc", "select count(*) from pg_tables where schemaname='public' and tablename <> 'alembic_version'"],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        assert int(remaining.stdout.strip()) == 0
        reupgrade = subprocess.run(
            [alembic, "upgrade", "head"],
            cwd=backend,
            env=env,
            capture_output=True,
            text=True,
        )
        assert reupgrade.returncode == 0, reupgrade.stderr
    finally:
        subprocess.run([dropdb, "--if-exists", db_name], check=False, capture_output=True, env=env)
