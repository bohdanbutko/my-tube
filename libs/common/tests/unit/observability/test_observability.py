import json
import logging

import pytest
import structlog
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mytube_common.observability import setup_logging, setup_observability


class Spans(SimpleSpanProcessor):
    """Exports every span to memory and remembers that it was shut down."""

    def __init__(self) -> None:
        self.memory = InMemorySpanExporter()
        self.shut_down = False
        super().__init__(self.memory)

    def shutdown(self) -> None:
        self.shut_down = True
        super().shutdown()

    @property
    def finished(self) -> list[ReadableSpan]:
        return list(self.memory.get_finished_spans())


@pytest.fixture
def spans() -> Spans:
    return Spans()


@pytest.fixture
def app(spans: Spans, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    monkeypatch.setenv("OTEL_SERVICE_NAME", "auth")
    app = FastAPI()

    @app.get("/ping")
    def ping() -> dict:
        structlog.get_logger().info("pinged", user="user-1")
        logging.getLogger("some.library").warning("from a library")
        return {}

    @app.get("/boom")
    def boom() -> None:
        try:
            raise ValueError("it broke")
        except ValueError:
            structlog.get_logger().error("failed", exc_info=True)
        return None

    @app.get("/health")
    def health() -> dict:
        return {}

    setup_observability(app, span_processor=spans)
    return app


def log_lines(capsys: pytest.CaptureFixture[str]) -> list[dict]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]


def test_a_request_is_a_server_span_of_the_service(app: FastAPI, spans: Spans):
    TestClient(app).get("/ping")

    (span,) = spans.finished
    assert span.name == "GET /ping"
    assert span.attributes is not None
    assert span.attributes["http.route"] == "/ping"
    assert span.resource.attributes["service.name"] == "auth"


def test_the_health_checks_make_no_spans(app: FastAPI, spans: Spans):
    TestClient(app).get("/health")

    assert spans.finished == []


def test_a_log_line_is_json_with_the_ids_of_the_span_of_the_request(
    app: FastAPI, spans: Spans, capsys: pytest.CaptureFixture[str]
):
    TestClient(app).get("/ping")

    (span,) = spans.finished
    pinged = next(line for line in log_lines(capsys) if line["event"] == "pinged")
    assert pinged["trace_id"] == format(span.context.trace_id, "032x")
    assert pinged["span_id"] == format(span.context.span_id, "016x")
    assert pinged["service"] == "auth"
    assert pinged["level"] == "info"
    assert pinged["user"] == "user-1"
    assert pinged["timestamp"].endswith("Z")


def test_a_log_line_outside_a_request_has_no_ids(app: FastAPI, capsys: pytest.CaptureFixture[str]):
    structlog.get_logger().info("starting")

    (line,) = log_lines(capsys)
    assert line["event"] == "starting"
    assert "trace_id" not in line
    assert "span_id" not in line


def test_the_logs_of_libraries_come_out_the_same_way_even_when_their_logger_has_a_handler_of_its_own(
    spans: Spans, capsys: pytest.CaptureFixture[str]
):
    # what uvicorn does: its loggers have their own handler and do not pass records on
    uvicorn = logging.getLogger("uvicorn.access")
    uvicorn.addHandler(logging.StreamHandler())
    uvicorn.propagate = False
    setup_observability(FastAPI(), span_processor=spans)

    uvicorn.info("GET /ping 200")
    logging.getLogger("some.library").warning("from a library")

    captured = capsys.readouterr()
    lines = [json.loads(line) for line in captured.out.splitlines() if line.startswith("{")]
    assert [(line["event"], line["level"]) for line in lines] == [
        ("GET /ping 200", "info"),
        ("from a library", "warning"),
    ]
    assert captured.err == ""  # the plain-text handler of uvicorn is gone, no line comes out twice


def test_an_exception_is_one_json_line(app: FastAPI, capsys: pytest.CaptureFixture[str]):
    TestClient(app).get("/boom")

    failed = next(line for line in log_lines(capsys) if line["event"] == "failed")
    assert failed["level"] == "error"
    assert "ValueError: it broke" in failed["exception"]


def test_setting_up_twice_does_not_repeat_the_lines(spans: Spans, capsys: pytest.CaptureFixture[str]):
    setup_observability(FastAPI(), span_processor=spans)
    setup_observability(FastAPI(), span_processor=spans)

    structlog.get_logger().info("once")

    assert [line["event"] for line in log_lines(capsys)] == ["once"]


def test_the_spans_are_flushed_when_the_application_stops(app: FastAPI, spans: Spans):
    with TestClient(app):
        assert not spans.shut_down

    assert spans.shut_down


def test_logging_can_be_set_up_without_an_application(capsys: pytest.CaptureFixture[str]):
    setup_logging("auth-outbox-publisher")

    structlog.get_logger().info("publishing", published=3)

    (line,) = log_lines(capsys)
    assert (line["event"], line["service"], line["published"]) == ("publishing", "auth-outbox-publisher", 3)
