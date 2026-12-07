from app.scenarios.dataset import build_scenarios
from app.scenarios.io import import_dataset, validate_dataset
from app.models import Project, Scenario


def _clone_scenarios(count: int) -> list[dict]:
    source = build_scenarios()
    clones = []
    index = 0
    while len(clones) < count:
        item = dict(source[index % len(source)])
        item["id"] = f"exp-{len(clones):03d}"
        item["name"] = f"{item['name']} expansion {len(clones)}"
        email = dict(item["initial_email"])
        email["subject"] = f"{email['subject']} [{item['id']}]"
        email["text"] = f"{email['text']} expansion {item['id']}"
        item["initial_email"] = email
        clones.append(item)
        index += 1
    return clones


def test_dataset_import_supports_one_hundred_plus_scenarios(db_session):
    scenarios = _clone_scenarios(120)
    validated = validate_dataset(
        {
            "name": "email-agent-reliability-expanded",
            "version": "2.0.0",
            "description": "Expansion support fixture",
            "scenarios": scenarios,
        }
    )
    assert validated["scenario_count"] == 120
    project = db_session.query(Project).filter(Project.slug == "default").one()
    imported = import_dataset(
        db_session,
        project,
        {
            "name": "email-agent-reliability-expanded",
            "version": "2.0.0",
            "description": "Expansion support fixture",
            "scenarios": scenarios,
        },
    )
    assert imported["imported"] is True
    assert imported["scenario_count"] == 120
    stored = db_session.query(Scenario).filter(Scenario.dataset_id == imported["id"]).count()
    assert stored == 120
