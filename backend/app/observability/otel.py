from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

_TRACER = None
_INITIALIZED = False


def get_tracer():
    global _TRACER, _INITIALIZED
    if _INITIALIZED:
        return _TRACER
    _INITIALIZED = True
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExportResult, ConsoleSpanExporter
    except Exception as exc:  # pragma: no cover - dependency is declared, keep runtime defensive
        logger.warning("OpenTelemetry unavailable", extra={"error": str(exc)})
        _TRACER = None
        return None

    class _SilentExporter:
        def export(self, spans):
            return SpanExportResult.SUCCESS

        def shutdown(self) -> None:
            return None

        def force_flush(self, timeout_millis: int = 30000) -> bool:
            return True

    settings = get_settings()
    provider = TracerProvider(resource=Resource.create({"service.name": settings.otel_service_name}))
    exporter = ConsoleSpanExporter() if settings.environment == "otel-console" else _SilentExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _TRACER = trace.get_tracer(settings.otel_service_name)
    return _TRACER


def emit_span(name: str, attributes: dict[str, Any] | None = None, *, error: str | None = None) -> None:
    tracer = get_tracer()
    if tracer is None:
        return
    with tracer.start_as_current_span(name) as span:
        for key, value in (attributes or {}).items():
            if value is None:
                continue
            if isinstance(value, (str, bool, int, float)):
                span.set_attribute(key, value)
            else:
                span.set_attribute(key, str(value))
        if error:
            span.set_attribute("error", True)
            span.set_attribute("error.message", error)
