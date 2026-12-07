from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Span, Trace, new_id, utcnow
from app.observability.otel import emit_span
from app.redaction import redact


class TraceRecorder:
    def __init__(self, db: Session) -> None:
        self.db = db

    def start_trace(
        self,
        *,
        experiment_id: str,
        name: str,
        experiment_scenario_id: str | None = None,
        execution_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Trace:
        trace = Trace(
            id=new_id(),
            experiment_id=experiment_id,
            experiment_scenario_id=experiment_scenario_id,
            execution_id=execution_id,
            name=name,
            status="running",
            attributes=redact(attributes or {}),
        )
        self.db.add(trace)
        self.db.flush()
        emit_span(
            f"trace.start:{name}",
            {
                "trace_id": trace.id,
                "experiment_id": experiment_id,
                "execution_id": execution_id,
            },
        )
        return trace

    def start_span(
        self,
        *,
        trace_id: str,
        name: str,
        kind: str,
        parent_span_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Span:
        span = Span(
            id=new_id(),
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            name=name,
            kind=kind,
            status="running",
            attributes=redact(attributes or {}),
        )
        self.db.add(span)
        self.db.flush()
        emit_span(
            name,
            {"trace_id": trace_id, "span_id": span.id, "kind": kind, "parent_span_id": parent_span_id},
        )
        return span

    def finish_span(
        self,
        span: Span,
        *,
        status: str = "ok",
        error_message: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Span:
        span.completed_at = utcnow()
        span.status = status
        span.error_message = error_message
        if span.started_at:
            started = span.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            span.latency_ms = int((span.completed_at - started).total_seconds() * 1000)
        if attributes:
            merged = dict(span.attributes or {})
            merged.update(redact(attributes))
            span.attributes = merged
        self.db.flush()
        emit_span(
            f"{span.name}.finish",
            {"span_id": span.id, "status": status, "latency_ms": span.latency_ms},
            error=error_message,
        )
        return span

    def finish_trace(self, trace: Trace, *, status: str = "ok", attributes: dict[str, Any] | None = None) -> Trace:
        trace.completed_at = datetime.now(timezone.utc)
        trace.status = status
        if attributes:
            merged = dict(trace.attributes or {})
            merged.update(redact(attributes))
            trace.attributes = merged
        self.db.flush()
        emit_span(
            f"trace.finish:{trace.name}",
            {"trace_id": trace.id, "status": status, "experiment_id": trace.experiment_id},
        )
        return trace
