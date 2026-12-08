from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agentmail.service import probe_rest_auth
from app.api.metrics import benchmark_comparison, failure_analysis, overview_metrics
from app.evaluation.regression import compare_experiments, latest_regression_report
from app.runtime.providers import probe_nvidia
from app.api.schemas import AgentConfigurationCreate, DatasetImport, ExperimentCreate, SettingUpdate
from app.redaction import redact
from app.scenarios.io import ScenarioDatasetError, detect_duplicates, export_dataset, import_dataset
from app.config import get_settings
from app.db.session import get_db
from app.mcp.client import AgentMailMcpClient
from app.mcp.protocol import McpProtocolError
from app.models import (
    JudgeEvaluation,
    AgentConfiguration,
    AgentExecution,
    AuditLog,
    EvaluationAssertion,
    EvaluationResult,
    Experiment,
    ExperimentScenario,
    Job,
    LabSetting,
    Project,
    Scenario,
    ScenarioDataset,
    Span,
    ToolInvocation,
    Trace,
)
from app.seed import seed_database

router = APIRouter()


def _project(db: Session) -> Project:
    seed_database(db)
    project = db.query(Project).filter(Project.slug == "default").one()
    return project


def _owned_experiment(db: Session, experiment_id: str) -> Experiment:
    project = _project(db)
    experiment = db.get(Experiment, experiment_id)
    if experiment is None or experiment.project_id != project.id:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return experiment


@router.get("/health")
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    payload = {
        "status": "ok",
        "database": "ok",
        "agentmail_api_key_configured": bool(settings.agentmail_api_key),
        "openai_api_key_configured": bool(settings.openai_api_key),
        "anthropic_api_key_configured": bool(settings.anthropic_api_key),
        "nvidia_api_key_configured": bool(settings.nvidia_api_key),
        "nvidia_model_configured": bool(settings.nvidia_model),
    }
    try:
        db.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception:
        payload["status"] = "degraded"
        payload["database"] = "error"
        return JSONResponse(payload, status_code=503)
    return payload


@router.get("/api/overview")
def overview(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    return overview_metrics(db, project.id)


@router.get("/api/experiments")
def list_experiments(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    rows = db.query(Experiment).filter(Experiment.project_id == project.id).order_by(Experiment.created_at.desc()).all()
    return {
        "experiments": [
            {
                "id": row.id,
                "name": row.name,
                "status": row.status,
                "agent_configuration_id": row.agent_configuration_id,
                "dataset_id": row.dataset_id,
                "dataset_version": row.dataset_version,
                "dry_run": row.dry_run,
                "summary": row.summary,
                "created_at": row.created_at,
                "started_at": row.started_at,
                "completed_at": row.completed_at,
                "error_message": row.error_message,
            }
            for row in rows
        ]
    }


@router.post("/api/experiments")
def create_experiment(payload: ExperimentCreate, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    config = db.get(AgentConfiguration, payload.agent_configuration_id)
    dataset = db.get(ScenarioDataset, payload.dataset_id)
    if (
        config is None
        or dataset is None
        or config.project_id != project.id
        or dataset.project_id != project.id
    ):
        raise HTTPException(status_code=400, detail="Unknown agent configuration or dataset")
    settings = get_settings()
    experiment = Experiment(
        project_id=project.id,
        name=payload.name,
        status="queued",
        agent_configuration_id=config.id,
        dataset_id=dataset.id,
        dataset_version=dataset.version,
        evaluation_version=settings.evaluation_version,
        dry_run=payload.dry_run,
        execution_settings={
            "max_steps": config.max_steps,
            "timeout_seconds": config.timeout_seconds,
            "prompt_version": config.prompt_version,
            "model": config.model,
        },
    )
    db.add(experiment)
    db.flush()
    query = db.query(Scenario).filter(Scenario.dataset_id == dataset.id)
    if payload.scenario_keys:
        query = query.filter(Scenario.scenario_key.in_(payload.scenario_keys))
    scenarios = query.all()
    if not scenarios:
        raise HTTPException(status_code=400, detail="No scenarios selected")
    for scenario in scenarios:
        db.add(ExperimentScenario(experiment_id=experiment.id, scenario_id=scenario.id, status="queued"))
    db.add(Job(experiment_id=experiment.id, status="queued"))
    db.commit()
    return {"id": experiment.id, "status": experiment.status, "scenario_count": len(scenarios)}


@router.get("/api/experiments/{experiment_id}")
def get_experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    experiment = _owned_experiment(db, experiment_id)
    rows = db.query(ExperimentScenario).filter(ExperimentScenario.experiment_id == experiment_id).all()
    scenario_results = []
    for row in rows:
        scenario = db.get(Scenario, row.scenario_id)
        evaluation = (
            db.query(EvaluationResult)
            .filter(EvaluationResult.experiment_scenario_id == row.id)
            .order_by(EvaluationResult.created_at.desc())
            .first()
        )
        execution = (
            db.query(AgentExecution)
            .filter(AgentExecution.experiment_scenario_id == row.id)
            .order_by(AgentExecution.created_at.desc())
            .first()
        )
        trace = None
        if execution is not None:
            trace = (
                db.query(Trace)
                .filter(Trace.execution_id == execution.id)
                .order_by(Trace.created_at.desc())
                .first()
            )
        scenario_results.append(
            {
                "id": row.id,
                "scenario_key": scenario.scenario_key if scenario else None,
                "name": scenario.name if scenario else None,
                "difficulty": scenario.difficulty if scenario else None,
                "category": scenario.category if scenario else None,
                "status": row.status,
                "outcome": row.outcome,
                "failure_category": row.failure_category,
                "score": row.score,
                "error_message": row.error_message,
                "execution_id": execution.id if execution else None,
                "trace_id": trace.id if trace else None,
                "evaluation_id": evaluation.id if evaluation else None,
                "explanation": evaluation.explanation if evaluation else None,
            }
        )
    config = db.get(AgentConfiguration, experiment.agent_configuration_id)
    experiment_trace = (
        db.query(Trace)
        .filter(Trace.experiment_id == experiment_id, Trace.execution_id.is_(None))
        .order_by(Trace.created_at.desc())
        .first()
    )
    return {
        "experiment": {
            "id": experiment.id,
            "name": experiment.name,
            "status": experiment.status,
            "dataset_version": experiment.dataset_version,
            "evaluation_version": experiment.evaluation_version,
            "dry_run": experiment.dry_run,
            "summary": experiment.summary,
            "execution_settings": experiment.execution_settings,
            "error_message": experiment.error_message,
            "started_at": experiment.started_at,
            "completed_at": experiment.completed_at,
            "created_at": experiment.created_at,
            "trace_id": experiment_trace.id if experiment_trace else None,
        },
        "agent_configuration": {
            "id": config.id,
            "name": config.name,
            "provider": config.provider,
            "model": config.model,
            "prompt_version": config.prompt_version,
            "version": config.version,
        }
        if config
        else None,
        "scenarios": scenario_results,
    }


@router.get("/api/datasets")
def list_datasets(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    rows = (
        db.query(ScenarioDataset)
        .filter(ScenarioDataset.project_id == project.id)
        .order_by(ScenarioDataset.created_at.desc())
        .all()
    )
    return {
        "datasets": [
            {
                "id": row.id,
                "name": row.name,
                "version": row.version,
                "description": row.description,
                "scenario_count": row.scenario_count,
                "checksum": row.checksum,
            }
            for row in rows
        ]
    }


@router.get("/api/datasets/export")
def export_current_dataset(dataset_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    if dataset_id:
        dataset = db.get(ScenarioDataset, dataset_id)
        if dataset is None or dataset.project_id != project.id:
            raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        return export_dataset(db, dataset_id)
    except ScenarioDatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/datasets/import")
def import_scenario_dataset(payload: DatasetImport, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    try:
        return import_dataset(db, project, payload.model_dump())
    except ScenarioDatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/datasets/duplicates")
def dataset_duplicates(dataset_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    if dataset_id:
        dataset = db.get(ScenarioDataset, dataset_id)
        if dataset is None or dataset.project_id != project.id:
            raise HTTPException(status_code=404, detail="Dataset not found")
    payload = export_dataset(db, dataset_id)
    duplicates = detect_duplicates(payload.get("scenarios") or [])
    return {
        "dataset_id": payload.get("id"),
        "version": payload.get("version"),
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
    }


@router.get("/api/scenarios")
def list_scenarios(dataset_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    query = db.query(Scenario).join(ScenarioDataset, Scenario.dataset_id == ScenarioDataset.id).filter(
        ScenarioDataset.project_id == project.id
    )
    if dataset_id:
        dataset = db.get(ScenarioDataset, dataset_id)
        if dataset is None or dataset.project_id != project.id:
            raise HTTPException(status_code=404, detail="Dataset not found")
        query = query.filter(Scenario.dataset_id == dataset_id)
    else:
        latest = (
            db.query(ScenarioDataset)
            .filter(ScenarioDataset.project_id == project.id)
            .order_by(ScenarioDataset.created_at.desc())
            .first()
        )
        if latest is not None:
            query = query.filter(Scenario.dataset_id == latest.id)
    rows = query.order_by(Scenario.scenario_key).all()
    return {
        "scenarios": [
            {
                "id": row.id,
                "scenario_key": row.scenario_key,
                "name": row.name,
                "description": row.description,
                "difficulty": row.difficulty,
                "category": row.category,
                "failure_category": row.failure_category,
                "definition": row.definition,
            }
            for row in rows
        ]
    }


@router.get("/api/agent-configurations")
def list_configs(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    rows = db.query(AgentConfiguration).filter(AgentConfiguration.project_id == project.id).all()
    return {
        "configurations": [
            {
                "id": row.id,
                "name": row.name,
                "version": row.version,
                "provider": row.provider,
                "model": row.model,
                "prompt_version": row.prompt_version,
                "temperature": row.temperature,
                "max_steps": row.max_steps,
                "system_prompt": row.system_prompt,
            }
            for row in rows
        ]
    }


@router.post("/api/agent-configurations")
def create_config(payload: AgentConfigurationCreate, db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    settings = get_settings()
    row = AgentConfiguration(
        project_id=project.id,
        name=payload.name,
        version=payload.version,
        provider=payload.provider,
        model=payload.model,
        system_prompt=payload.system_prompt,
        prompt_version=settings.prompt_version,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        max_steps=payload.max_steps,
        timeout_seconds=payload.timeout_seconds,
        tool_allowlist=payload.tool_allowlist,
        extra_params=payload.extra_params,
    )
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.get("/api/traces")
def list_traces(
    experiment_id: str | None = None,
    execution_id: str | None = None,
    status: str | None = None,
    name: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db)
    query = db.query(Trace).join(Experiment, Trace.experiment_id == Experiment.id).filter(Experiment.project_id == project.id)
    if experiment_id:
        _owned_experiment(db, experiment_id)
        query = query.filter(Trace.experiment_id == experiment_id)
    if execution_id:
        query = query.filter(Trace.execution_id == execution_id)
    if status:
        query = query.filter(Trace.status == status)
    if name:
        query = query.filter(Trace.name.ilike(f"%{name}%"))
    rows = query.order_by(Trace.created_at.desc()).limit(200).all()
    return {
        "traces": [
            {
                "id": row.id,
                "experiment_id": row.experiment_id,
                "experiment_scenario_id": row.experiment_scenario_id,
                "execution_id": row.execution_id,
                "name": row.name,
                "status": row.status,
                "started_at": row.started_at,
                "completed_at": row.completed_at,
            }
            for row in rows
        ]
    }


@router.get("/api/traces/{trace_id}")
def get_trace(trace_id: str, db: Session = Depends(get_db)) -> dict:
    trace = db.get(Trace, trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    _owned_experiment(db, trace.experiment_id)
    spans = db.query(Span).filter(Span.trace_id == trace_id).order_by(Span.started_at).all()
    invocations = []
    assertions = []
    evaluation = None
    if trace.execution_id:
        invocations = (
            db.query(ToolInvocation)
            .filter(ToolInvocation.execution_id == trace.execution_id)
            .order_by(ToolInvocation.started_at)
            .all()
        )
        evaluation = (
            db.query(EvaluationResult).filter(EvaluationResult.execution_id == trace.execution_id).first()
        )
        if evaluation:
            assertions = (
                db.query(EvaluationAssertion)
                .filter(EvaluationAssertion.evaluation_result_id == evaluation.id)
                .all()
            )
    judge = None
    if evaluation is not None:
        judge = (
            db.query(JudgeEvaluation)
            .filter(JudgeEvaluation.evaluation_result_id == evaluation.id)
            .order_by(JudgeEvaluation.created_at.desc())
            .first()
        )
    return {
        "trace": {
            "id": trace.id,
            "name": trace.name,
            "status": trace.status,
            "experiment_id": trace.experiment_id,
            "execution_id": trace.execution_id,
            "attributes": redact(trace.attributes or {}),
            "started_at": trace.started_at,
            "completed_at": trace.completed_at,
        },
        "spans": [
            {
                "id": span.id,
                "parent_span_id": span.parent_span_id,
                "name": span.name,
                "kind": span.kind,
                "status": span.status,
                "latency_ms": span.latency_ms,
                "error_message": span.error_message,
                "attributes": redact(span.attributes or {}),
                "started_at": span.started_at,
                "completed_at": span.completed_at,
            }
            for span in spans
        ],
        "tool_invocations": [
            {
                "id": item.id,
                "tool_name": item.tool_name,
                "arguments": redact(item.arguments),
                "response": redact(item.response) if item.response is not None else None,
                "success": item.success,
                "blocked_by_safety": item.blocked_by_safety,
                "dry_run": item.dry_run,
                "retry_count": item.retry_count,
                "latency_ms": item.latency_ms,
                "error_message": item.error_message,
                "started_at": item.started_at,
            }
            for item in invocations
        ],
        "evaluation": {
            "passed": evaluation.passed,
            "score": evaluation.score,
            "failure_category": evaluation.failure_category,
            "failure_class": evaluation.failure_class,
            "explanation": evaluation.explanation,
            "expected": evaluation.expected,
            "actual": evaluation.actual,
            "dimension_scores": evaluation.dimension_scores,
            "evaluation_version": evaluation.evaluation_version,
        }
        if evaluation
        else None,
        "judge": {
            "judge_model": judge.judge_model,
            "rubric_version": judge.rubric_version,
            "prompt_version": judge.prompt_version,
            "score": judge.score,
            "passed": judge.passed,
            "rationale": judge.rationale,
        }
        if judge
        else None,
        "assertions": [
            {
                "dimension": item.dimension,
                "assertion_key": item.assertion_key,
                "passed": item.passed,
                "expected": item.expected,
                "actual": item.actual,
                "explanation": item.explanation,
            }
            for item in assertions
        ],
    }


@router.get("/api/failures")
def failures(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    return failure_analysis(db, project.id)


@router.get("/api/benchmarks")
def benchmarks(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    return benchmark_comparison(db, project.id)


@router.get("/api/regressions")
def regressions(
    baseline_id: str | None = None,
    candidate_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    if baseline_id and candidate_id:
        _owned_experiment(db, baseline_id)
        _owned_experiment(db, candidate_id)
        try:
            report = compare_experiments(db, baseline_id, candidate_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc
        report["available"] = True
        return report
    project = _project(db)
    return latest_regression_report(db, project.id)


@router.get("/api/settings")
def get_lab_settings(db: Session = Depends(get_db)) -> dict:
    _project(db)
    rows = db.query(LabSetting).all()
    settings = get_settings()
    return {
        "settings": {row.key: row.value for row in rows},
        "runtime": {
            "agentmail_mcp_url": settings.agentmail_mcp_url,
            "dry_run": settings.lab_dry_run,
            "allow_external_send": settings.lab_allow_external_send,
            "evaluation_version": settings.evaluation_version,
        },
    }


@router.put("/api/settings/{key}")
def update_setting(key: str, payload: SettingUpdate, db: Session = Depends(get_db)) -> dict:
    if key == "allow_external_send" and payload.value.get("enabled"):
        if not str(payload.value.get("approved_by") or "").strip():
            raise HTTPException(status_code=400, detail="External email requires human approval via approved_by")
    row = db.query(LabSetting).filter(LabSetting.key == key).one_or_none()
    if row is None:
        row = LabSetting(key=key, value=payload.value)
        db.add(row)
    else:
        row.value = payload.value
    db.add(
        AuditLog(
            experiment_id=None,
            actor="operator",
            action=f"setting:{key}",
            resource="lab_settings",
            allowed=True,
            details=payload.value,
        )
    )
    db.commit()
    return {"key": key, "value": row.value}


@router.get("/api/audit-logs")
def list_audit_logs(db: Session = Depends(get_db)) -> dict:
    project = _project(db)
    experiment_ids = [row.id for row in db.query(Experiment.id).filter(Experiment.project_id == project.id)]
    rows = (
        db.query(AuditLog)
        .filter((AuditLog.experiment_id.is_(None)) | (AuditLog.experiment_id.in_(experiment_ids or ["_none_"])))
        .order_by(AuditLog.created_at.desc())
        .limit(200)
        .all()
    )
    return {
        "audit_logs": [
            {
                "id": row.id,
                "experiment_id": row.experiment_id,
                "actor": row.actor,
                "action": row.action,
                "resource": row.resource,
                "allowed": row.allowed,
                "details": row.details,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@router.post("/api/integrations/agentmail/probe")
async def probe_agentmail() -> dict:
    rest = await probe_rest_auth()
    mcp_result: dict = {"ok": False}
    client = AgentMailMcpClient()
    try:
        info = await client.connect()
        tools = [tool.get("name") for tool in client.discovered_tools]
        mcp_result = {"ok": True, "tool_count": len(tools), "tools": tools, "server": info.get("serverInfo")}
    except McpProtocolError as exc:
        mcp_result = {"ok": False, "reason": str(exc)}
    finally:
        await client.close()
    return {"rest": rest, "mcp": mcp_result}


@router.post("/api/integrations/nvidia/probe")
async def probe_nvidia_provider() -> dict:
    return await probe_nvidia()
