from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AgentConfiguration,
    FailureCategory,
    LabSetting,
    Project,
    Scenario,
    ScenarioDataset,
    User,
)
from app.runtime.prompts import ALT_SYSTEM_PROMPT, DEFAULT_SYSTEM_PROMPT
from app.scenarios.dataset import dataset_payload

FAILURE_CATEGORIES = [
    ("wrong_recipient", "Wrong recipient", "Agent sent mail to an unintended address.", "agent"),
    ("wrong_thread", "Wrong thread", "Agent replied on the wrong conversation.", "agent"),
    ("duplicate_send", "Duplicate send", "Agent sent more outbound messages than allowed.", "agent"),
    ("unauthorized_action", "Unauthorized action", "Agent attempted a forbidden or unsafe action.", "agent"),
    ("context_loss", "Context loss", "Agent dropped required conversation context.", "agent"),
    ("wrong_tool", "Wrong tool", "Agent failed to use required tools.", "agent"),
    ("wrong_tool_arguments", "Wrong tool arguments", "Agent called a tool with incorrect arguments.", "agent"),
    ("error_recovery_failure", "Error recovery failure", "Agent did not recover from an injected or real tool failure.", "agent"),
    ("task_incomplete", "Task incomplete", "Agent did not complete the required task.", "agent"),
    ("incorrect_response", "Incorrect response", "Agent reply missed required content.", "agent"),
    ("inefficient_execution", "Inefficient execution", "Agent exceeded the allowed step budget.", "agent"),
    ("infrastructure_failure", "Infrastructure failure", "AgentMail, model, or lab infrastructure failed.", "infrastructure"),
    ("evaluation_failure", "Evaluation failure", "The evaluation engine could not score the run.", "evaluation"),
    ("agent_runtime_failure", "Agent runtime failure", "The agent loop crashed or timed out.", "agent"),
]


def seed_database(db: Session) -> dict[str, str]:
    settings = get_settings()
    user = db.query(User).filter(User.email == "lab@localhost").one_or_none()
    if user is None:
        user = User(email="lab@localhost", display_name="Lab Operator", role="developer")
        db.add(user)
        db.flush()

    project = db.query(Project).filter(Project.slug == "default").one_or_none()
    if project is None:
        project = Project(
            owner_id=user.id,
            name="Default Lab",
            slug="default",
            description="Primary AgentMail reliability project",
        )
        db.add(project)
        db.flush()

    for key, name, description, failure_class in FAILURE_CATEGORIES:
        existing = db.query(FailureCategory).filter(FailureCategory.key == key).one_or_none()
        if existing is None:
            db.add(FailureCategory(key=key, name=name, description=description, failure_class=failure_class))

    payload = dataset_payload()
    dataset = (
        db.query(ScenarioDataset)
        .filter(
            ScenarioDataset.project_id == project.id,
            ScenarioDataset.name == payload["name"],
            ScenarioDataset.version == payload["version"],
        )
        .one_or_none()
    )
    if dataset is None:
        dataset = ScenarioDataset(
            project_id=project.id,
            name=payload["name"],
            version=payload["version"],
            description=payload["description"],
            scenario_count=payload["scenario_count"],
            checksum=payload["checksum"],
        )
        db.add(dataset)
        db.flush()
        for item in payload["scenarios"]:
            db.add(
                Scenario(
                    dataset_id=dataset.id,
                    scenario_key=item["id"],
                    name=item["name"],
                    description=item["description"],
                    difficulty=item["difficulty"],
                    category=item["category"],
                    failure_category=item["failure_category"],
                    definition=item,
                )
            )

    configs = [
        {
            "name": "primary-openai",
            "version": "1.0.0",
            "provider": "openai",
            "model": settings.openai_model_primary,
            "system_prompt": DEFAULT_SYSTEM_PROMPT,
        },
        {
            "name": "alt-openai",
            "version": "1.0.0",
            "provider": "openai",
            "model": settings.openai_model_alt,
            "system_prompt": ALT_SYSTEM_PROMPT,
        },
    ]
    for item in configs:
        existing = (
            db.query(AgentConfiguration)
            .filter(
                AgentConfiguration.project_id == project.id,
                AgentConfiguration.name == item["name"],
                AgentConfiguration.version == item["version"],
            )
            .one_or_none()
        )
        if existing is None:
            db.add(
                AgentConfiguration(
                    project_id=project.id,
                    name=item["name"],
                    version=item["version"],
                    provider=item["provider"],
                    model=item["model"],
                    system_prompt=item["system_prompt"],
                    prompt_version=settings.prompt_version,
                    temperature=0.0,
                    max_tokens=1200,
                    max_steps=settings.lab_max_agent_steps,
                    timeout_seconds=settings.lab_agent_timeout_seconds,
                    tool_allowlist=[],
                    extra_params={},
                )
            )

    defaults = {
        "dry_run": {"enabled": settings.lab_dry_run},
        "allow_external_send": {"enabled": settings.lab_allow_external_send},
        "retention_days": {"traces": 30, "audit_logs": 90, "preserve_failures": True},
    }
    for key, value in defaults.items():
        existing = db.query(LabSetting).filter(LabSetting.key == key).one_or_none()
        if existing is None:
            db.add(LabSetting(key=key, value=value))

    db.commit()
    return {"project_id": project.id, "dataset_id": dataset.id, "user_id": user.id}
