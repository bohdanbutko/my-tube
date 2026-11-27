import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from metrics_support import points
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mytube_common.observability import setup_metrics, setup_observability


@pytest.fixture
def app_with_metrics(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "auth")
    reader = InMemoryMetricReader()
    app = FastAPI()

    @app.get("/ping")
    def ping() -> dict:
        return {}

    @app.get("/videos/{video_id}")
    def video(video_id: str) -> dict:
        return {}

    @app.get("/boom")
    def boom() -> dict:
        raise RuntimeError("it broke")

    @app.get("/health")
    def health() -> dict:
        return {}

    setup_observability(app, span_processor=SimpleSpanProcessor(InMemorySpanExporter()), metric_reader=reader)
    return TestClient(app, raise_server_exceptions=False), reader


def duration_points(reader):
    return points(reader, "http.server.duration")


def test_every_request_is_counted_with_its_method_and_status_so_rate_errors_and_duration_can_be_read(app_with_metrics):
    client, reader = app_with_metrics

    client.get("/ping")
    client.get("/ping")
    client.get("/boom")

    by_status = {(a["http.method"], a["http.status_code"]): count for a, count in duration_points(reader)}
    assert by_status == {("GET", 200): 2, ("GET", 500): 1}


def test_the_address_of_a_request_is_not_a_label_of_the_measurements(app_with_metrics):
    """An address that has an id in it (`/videos/<id>`) would make a series of its own for every video."""
    client, reader = app_with_metrics

    client.get("/ping")

    assert all("http.target" not in attributes for attributes, _ in duration_points(reader))


def test_the_route_template_is_a_label_so_the_slow_endpoint_can_be_found_and_the_ids_do_not_multiply_series(
    app_with_metrics,
):
    client, reader = app_with_metrics

    client.get("/videos/1")
    client.get("/videos/2")

    routes = {a["http.route"]: count for a, count in points(reader, "http.server.request.duration")}
    assert routes == {"/videos/{video_id}": 2}


def test_the_health_checks_are_not_measured(app_with_metrics):
    client, reader = app_with_metrics

    client.get("/health")

    assert duration_points(reader) == []


def test_a_process_without_http_gets_a_meter_provider_that_names_the_service(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "video-catalog-consumer")
    reader = InMemoryMetricReader()

    provider = setup_metrics(metric_reader=reader)
    provider.get_meter("test").create_counter("things").add(1)

    data = reader.get_metrics_data()
    assert data is not None
    assert data.resource_metrics[0].resource.attributes["service.name"] == "video-catalog-consumer"
