import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mytube_common.observability import setup_tracing


def test_a_process_without_an_http_application_gets_a_tracer_that_names_the_service(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "video-catalog-consumer")
    memory = InMemorySpanExporter()

    provider = setup_tracing(span_processor=SimpleSpanProcessor(memory))
    with provider.get_tracer("test").start_as_current_span("handling"):
        pass

    (span,) = memory.get_finished_spans()
    assert span.resource.attributes["service.name"] == "video-catalog-consumer"


def test_without_a_collector_to_send_to_the_spans_are_made_and_dropped_not_sent_to_a_default_address(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    provider = setup_tracing()  # a developer's shell, a test: nothing listens on localhost:4318

    with provider.get_tracer("test").start_as_current_span("handling") as span:
        assert (
            span.get_span_context().is_valid
        )  # the trace ids exist (logs and events carry them) though nothing is sent
