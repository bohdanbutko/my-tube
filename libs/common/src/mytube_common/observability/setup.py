import logging
import os
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import structlog
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

if TYPE_CHECKING:
    from fastapi import FastAPI

HANDLER_NAME = "mytube-json-stdout"
# Health checks run every few seconds; they would flood the traces. The send/receive spans of ASGI only add noise.
EXCLUDED_URLS = "/health$,/ready$"
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def setup_observability(app: FastAPI, span_processor: SpanProcessor | None = None) -> None:
    """Traces of the HTTP requests over OTLP and JSON logs with the trace ids on stdout (0033).

    Called by the service's composition root. The standard OTEL_* variables configure it
    (OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT, ...). A test passes its own `span_processor`.
    """
    resource = Resource.create()
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(span_processor or BatchSpanProcessor(OTLPSpanExporter()))
    _make_global(provider)
    FastAPIInstrumentor.instrument_app(
        app, tracer_provider=provider, excluded_urls=EXCLUDED_URLS, exclude_spans=["receive", "send"]
    )
    _shutdown_with(app, provider)
    setup_logging(str(resource.attributes["service.name"]))


def setup_tracing(span_processor: SpanProcessor | None = None) -> TracerProvider:
    """Spans for a process without an HTTP application (a consumer, a worker, the outbox publisher): what the library
    does (publishing and handling an event) and what the code does by hand are spans of the traces of the events.

    The spans go to the collector when `OTEL_EXPORTER_OTLP_ENDPOINT` is set, and nowhere otherwise (the trace ids
    exist all the same). A test passes its own `span_processor`. Returns the provider: `shutdown()` it before the
    process ends, so the spans that are still waiting are sent.
    """
    provider = TracerProvider(resource=Resource.create())
    if span_processor is None and os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        span_processor = BatchSpanProcessor(OTLPSpanExporter())
    if span_processor is not None:
        provider.add_span_processor(span_processor)
    _make_global(provider)
    return provider


def _make_global(provider: TracerProvider) -> None:
    """The provider of the process, for the spans of the library (`trace.get_tracer`). It is set once: a second call
    (a test, a second setup) keeps the first, as OpenTelemetry does not allow replacing it."""
    if isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider):
        trace.set_tracer_provider(provider)


def _shutdown_with(app: FastAPI, provider: TracerProvider) -> None:
    """Sends the spans that are still waiting when the application stops."""
    lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def with_flush(app: FastAPI) -> AsyncGenerator[Any]:
        try:
            async with lifespan(app) as state:
                yield state
        finally:
            provider.shutdown()

    app.router.lifespan_context = with_flush


class StdoutHandler(logging.StreamHandler):
    """Writes to the current sys.stdout (a test replaces it)."""

    def __init__(self) -> None:
        super().__init__()
        self.set_name(HANDLER_NAME)

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _value) -> None:
        pass


def setup_logging(service: str | None = None) -> None:
    """JSON log lines with the trace ids on stdout, for the logs of our code and of libraries alike.

    `service` is the name in the `service` field of every line; by default OTEL_SERVICE_NAME. For a process without
    an HTTP application (the outbox publisher, a consumer); `setup_observability` calls it itself.
    """
    service = service or str(Resource.create().attributes["service.name"])

    def add_service(_logger: Any, _method: str, event: dict) -> dict:
        event["service"] = service
        return event

    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        add_service,
        _add_trace_ids,
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,  # a second setup must take effect
    )
    handler = StdoutHandler()
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,  # the records of libraries get the same fields
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    root = logging.getLogger()
    for old in [old for old in root.handlers if old.get_name() == HANDLER_NAME]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for name in UVICORN_LOGGERS:  # uvicorn gives its loggers handlers of their own
        uvicorn = logging.getLogger(name)
        uvicorn.handlers.clear()
        uvicorn.propagate = True


def _add_trace_ids(_logger: Any, _method: str, event: dict) -> dict:
    context = trace.get_current_span().get_span_context()
    if context.is_valid:
        event["trace_id"] = format(context.trace_id, "032x")
        event["span_id"] = format(context.span_id, "016x")
    return event
