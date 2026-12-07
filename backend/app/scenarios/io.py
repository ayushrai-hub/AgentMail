from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import Project, Scenario, ScenarioDataset
from app.scenarios.dataset import DATASET_NAME, DATASET_VERSION, dataset_payload

REQUIRED_FIELDS = {
    "id",
    "name",
    "description",
    "difficulty",
    "category",
    "failure_category",
    "initial_email",
    "conversation_history",
    "expected_behavior",
    "expected_tools",
    "expected_recipient",
    "expected_thread",
    "expected_final_outcome",
    "assertions",
}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}


class ScenarioDatasetError(ValueError):
    pass


def scenario_fingerprint(scenario: dict[str, Any]) -> str:
    email = scenario.get("initial_email") or {}
    payload = {
        "subject": email.get("subject"),
        "text": email.get("text"),
        "expected_behavior": scenario.get("expected_behavior"),
        "expected_final_outcome": scenario.get("expected_final_outcome"),
    }
    encoded = json.dumps(payload, sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def validate_dataset(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ScenarioDatasetError("Dataset payload must be an object")
    name = payload.get("name") or DATASET_NAME
    version = payload.get("version") or DATASET_VERSION
    scenarios = payload.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ScenarioDatasetError("Dataset must include a non-empty scenarios array")

    ids: list[str] = []
    fingerprints: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise ScenarioDatasetError(f"Scenario at index {index} is not an object")
        missing = sorted(REQUIRED_FIELDS - set(scenario))
        if missing:
            raise ScenarioDatasetError(f"Scenario {scenario.get('id') or index} missing fields: {', '.join(missing)}")
        scenario_id = str(scenario["id"])
        if scenario_id in ids:
            duplicates.append({"kind": "id", "scenario_id": scenario_id})
        ids.append(scenario_id)
        if scenario.get("difficulty") not in ALLOWED_DIFFICULTIES:
            raise ScenarioDatasetError(f"Scenario {scenario_id} has unsupported difficulty {scenario.get('difficulty')}")
        if not scenario.get("assertions"):
            raise ScenarioDatasetError(f"Scenario {scenario_id} has no evaluation assertions")
        if not (scenario.get("expected_final_outcome") or {}).get("action"):
            raise ScenarioDatasetError(f"Scenario {scenario_id} has no expected outcome")
        if not isinstance(scenario.get("conversation_history"), list):
            raise ScenarioDatasetError(f"Scenario {scenario_id} conversation_history must be a list")
        fingerprint = scenario_fingerprint(scenario)
        if fingerprint in fingerprints:
            duplicates.append(
                {
                    "kind": "content",
                    "scenario_id": scenario_id,
                    "duplicate_of": fingerprints[fingerprint],
                }
            )
        else:
            fingerprints[fingerprint] = scenario_id

    if duplicates:
        raise ScenarioDatasetError(f"Duplicate scenarios detected: {duplicates}")

    ordered = sorted(scenarios, key=lambda item: str(item.get("id") or ""))
    encoded = json.dumps(
        {"name": name, "version": version, "description": payload.get("description") or "", "scenarios": ordered},
        sort_keys=True,
    ).encode()
    checksum = hashlib.sha256(encoded).hexdigest()
    return {
        "name": name,
        "version": version,
        "description": payload.get("description") or "",
        "scenarios": scenarios,
        "scenario_count": len(scenarios),
        "checksum": checksum,
        "duplicates": detect_duplicates(scenarios),
    }


def detect_duplicates(scenarios: list[dict[str, Any]]) -> list[dict[str, str]]:
    ids: list[str] = []
    fingerprints: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    for scenario in scenarios:
        scenario_id = str(scenario.get("id") or "")
        if scenario_id in ids:
            duplicates.append({"kind": "id", "scenario_id": scenario_id})
        ids.append(scenario_id)
        fingerprint = scenario_fingerprint(scenario)
        if fingerprint in fingerprints:
            duplicates.append(
                {
                    "kind": "content",
                    "scenario_id": scenario_id,
                    "duplicate_of": fingerprints[fingerprint],
                }
            )
        else:
            fingerprints[fingerprint] = scenario_id
    return duplicates


def export_dataset(db: Session, dataset_id: str | None = None) -> dict[str, Any]:
    query = db.query(ScenarioDataset)
    dataset = db.get(ScenarioDataset, dataset_id) if dataset_id else query.order_by(ScenarioDataset.created_at.desc()).first()
    if dataset is None:
        payload = validate_dataset(dataset_payload())
        return payload
    rows = db.query(Scenario).filter(Scenario.dataset_id == dataset.id).order_by(Scenario.scenario_key).all()
    payload = {
        "id": dataset.id,
        "name": dataset.name,
        "version": dataset.version,
        "description": dataset.description,
        "checksum": dataset.checksum,
        "scenario_count": dataset.scenario_count,
        "scenarios": [row.definition for row in rows],
    }
    validate_dataset(payload)
    return payload


def import_dataset(db: Session, project: Project, payload: dict[str, Any]) -> dict[str, Any]:
    validated = validate_dataset(payload)
    existing = (
        db.query(ScenarioDataset)
        .filter(
            ScenarioDataset.project_id == project.id,
            ScenarioDataset.name == validated["name"],
            ScenarioDataset.version == validated["version"],
        )
        .one_or_none()
    )
    if existing is not None:
        existing_rows = db.query(Scenario).filter(Scenario.dataset_id == existing.id).all()
        existing_ids = {row.scenario_key for row in existing_rows}
        incoming_ids = {str(item["id"]) for item in validated["scenarios"]}
        existing_fingerprints = {scenario_fingerprint(row.definition) for row in existing_rows}
        incoming_fingerprints = {scenario_fingerprint(item) for item in validated["scenarios"]}
        same_content = existing_ids == incoming_ids and existing_fingerprints == incoming_fingerprints
        if existing.checksum == validated["checksum"] or same_content:
            return {
                "id": existing.id,
                "name": existing.name,
                "version": existing.version,
                "checksum": existing.checksum,
                "scenario_count": existing.scenario_count,
                "imported": False,
                "reason": "Dataset version already exists with the same content",
            }
        raise ScenarioDatasetError(
            f"Dataset {validated['name']} version {validated['version']} already exists with a different checksum"
        )

    dataset = ScenarioDataset(
        project_id=project.id,
        name=validated["name"],
        version=validated["version"],
        description=validated["description"],
        scenario_count=validated["scenario_count"],
        checksum=validated["checksum"],
    )
    db.add(dataset)
    db.flush()
    for item in validated["scenarios"]:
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
    db.commit()
    return {
        "id": dataset.id,
        "name": dataset.name,
        "version": dataset.version,
        "checksum": dataset.checksum,
        "scenario_count": dataset.scenario_count,
        "imported": True,
    }
