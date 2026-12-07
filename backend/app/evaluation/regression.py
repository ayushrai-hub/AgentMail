from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import EvaluationResult, Experiment, ExperimentScenario, Scenario


def _scenario_outcomes(db: Session, experiment_id: str) -> dict[str, dict]:
    rows = db.query(ExperimentScenario).filter(ExperimentScenario.experiment_id == experiment_id).all()
    outcomes: dict[str, dict] = {}
    for row in rows:
        scenario = db.get(Scenario, row.scenario_id)
        evaluation = (
            db.query(EvaluationResult)
            .filter(EvaluationResult.experiment_scenario_id == row.id)
            .order_by(EvaluationResult.created_at.desc())
            .first()
        )
        key = scenario.scenario_key if scenario else row.scenario_id
        outcomes[key] = {
            "scenario_key": key,
            "passed": bool(evaluation.passed) if evaluation else False,
            "score": evaluation.score if evaluation else row.score,
            "failure_category": (evaluation.failure_category if evaluation else row.failure_category),
            "failure_class": evaluation.failure_class if evaluation else None,
        }
    return outcomes


def compare_experiments(db: Session, baseline_id: str, candidate_id: str) -> dict:
    baseline = db.get(Experiment, baseline_id)
    candidate = db.get(Experiment, candidate_id)
    if baseline is None or candidate is None:
        raise KeyError("Unknown experiment")
    left = _scenario_outcomes(db, baseline_id)
    right = _scenario_outcomes(db, candidate_id)
    keys = sorted(set(left) | set(right))
    regressions = []
    improvements = []
    unchanged = []
    missing = []
    for key in keys:
        before = left.get(key)
        after = right.get(key)
        if before is None or after is None:
            missing.append({"scenario_key": key, "baseline": before, "candidate": after})
            continue
        item = {
            "scenario_key": key,
            "baseline_passed": before["passed"],
            "candidate_passed": after["passed"],
            "baseline_score": before["score"],
            "candidate_score": after["score"],
            "baseline_failure_category": before["failure_category"],
            "candidate_failure_category": after["failure_category"],
        }
        if before["passed"] and not after["passed"]:
            regressions.append(item)
        elif (not before["passed"]) and after["passed"]:
            improvements.append(item)
        else:
            unchanged.append(item)
    return {
        "baseline": {
            "id": baseline.id,
            "name": baseline.name,
            "status": baseline.status,
            "dataset_version": baseline.dataset_version,
            "evaluation_version": baseline.evaluation_version,
            "task_completion_rate": (baseline.summary or {}).get("task_completion_rate"),
        },
        "candidate": {
            "id": candidate.id,
            "name": candidate.name,
            "status": candidate.status,
            "dataset_version": candidate.dataset_version,
            "evaluation_version": candidate.evaluation_version,
            "task_completion_rate": (candidate.summary or {}).get("task_completion_rate"),
        },
        "regression_count": len(regressions),
        "improvement_count": len(improvements),
        "unchanged_count": len(unchanged),
        "missing_count": len(missing),
        "regressions": regressions,
        "improvements": improvements,
        "unchanged": unchanged,
        "missing": missing,
    }


def latest_regression_report(db: Session, project_id: str | None = None) -> dict:
    query = db.query(Experiment).filter(Experiment.status.in_(["completed", "failed"]))
    if project_id:
        query = query.filter(Experiment.project_id == project_id)
    experiments = query.order_by(Experiment.created_at.desc()).all()
    if len(experiments) < 2:
        return {
            "available": False,
            "reason": "Need at least two finished experiments to detect regressions.",
            "regressions": [],
        }
    candidate = experiments[0]
    candidate_keys = set(_scenario_outcomes(db, candidate.id))
    comparable = [
        item
        for item in experiments[1:]
        if item.dataset_version == candidate.dataset_version
        and item.evaluation_version == candidate.evaluation_version
    ]
    baseline = next(
        (item for item in comparable if set(_scenario_outcomes(db, item.id)) == candidate_keys),
        comparable[0] if comparable else experiments[1],
    )
    report = compare_experiments(db, baseline.id, candidate.id)
    report["available"] = True
    report["compared_scenario_count"] = report["unchanged_count"] + report["regression_count"] + report["improvement_count"]
    return report
