"""The trace of an upload goes on through the queue of the jobs (E2-S9) and the time of a job is measured (E11-S2)."""

import asyncio
from uuid import UUID, uuid7

import pytest
from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import HistogramDataPoint, InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from rabbit import drain
from test_worker import running, until

from video_processing.adapters.inbound.rabbitmq.worker import TranscodingWorker
from video_processing.adapters.outbound.rabbitmq.job_queue import RabbitMqJobQueue
from video_processing.application.process_video import Outcome

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _real_telemetry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_SDK_DISABLED", "false")  # the tests switch it off; these need real spans and measurements


class Traced:
    """Stands for ProcessVideo and remembers the span it ran in."""

    def __init__(self, *outcomes: Outcome) -> None:
        self.outcomes = list(outcomes)
        self.spans: list[trace.SpanContext] = []

    async def __call__(self, video_id: UUID, redelivered: bool) -> Outcome:
        self.spans.append(trace.get_current_span().get_span_context())
        return self.outcomes.pop(0) if self.outcomes else Outcome.DONE


def tracing() -> tuple[TracerProvider, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


async def test_a_job_is_done_in_a_span_of_the_trace_that_queued_it_and_a_retry_stays_in_it(rabbitmq_url: str):
    provider, exporter = tracing()
    video_id = uuid7()
    queue = RabbitMqJobQueue(rabbitmq_url, tracer_provider=provider)
    try:
        with provider.get_tracer("test").start_as_current_span("VideoUploaded handled") as handled:
            await queue.enqueue(video_id)
    finally:
        await queue.close()
    process = Traced(Outcome.RETRY, Outcome.DONE)
    worker = TranscodingWorker(rabbitmq_url, process, grace_seconds=5, retry_delay=0.1, tracer_provider=provider)

    stop, run = await running(worker)
    await until(lambda: len(process.spans) == 2)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    trace_id = handled.get_span_context().trace_id
    assert [span.trace_id for span in process.spans] == [trace_id, trace_id]  # both attempts, in the same trace
    jobs = [s for s in exporter.get_finished_spans() if s.name == "transcoding process"]
    assert [s.kind for s in jobs] == [SpanKind.CONSUMER, SpanKind.CONSUMER]
    assert {s.context.trace_id for s in jobs} == {trace_id}
    assert await drain(rabbitmq_url) == []


async def test_a_job_that_nobody_traced_starts_a_trace_of_its_own(rabbitmq_url: str):
    provider, exporter = tracing()
    queue = RabbitMqJobQueue(rabbitmq_url, tracer_provider=trace.NoOpTracerProvider())
    try:
        await queue.enqueue(uuid7())
    finally:
        await queue.close()
    process = Traced()
    worker = TranscodingWorker(rabbitmq_url, process, grace_seconds=5, retry_delay=0.1, tracer_provider=provider)

    stop, run = await running(worker)
    await until(lambda: process.spans)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    [job] = [s for s in exporter.get_finished_spans() if s.name == "transcoding process"]
    assert job.parent is None


async def test_the_time_of_each_job_is_measured_with_how_it_ended(rabbitmq_url: str):
    reader = InMemoryMetricReader()
    meters = MeterProvider(metric_readers=[reader])
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        await queue.enqueue(uuid7())
        await queue.enqueue(uuid7())
    finally:
        await queue.close()
    process = Traced(Outcome.DEAD, Outcome.DONE)
    worker = TranscodingWorker(rabbitmq_url, process, grace_seconds=5, retry_delay=0.1, meter_provider=meters)

    stop, run = await running(worker)
    await until(lambda: len(process.spans) == 2)
    await asyncio.sleep(0.3)  # the measurement is made when the answer is
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    data = reader.get_metrics_data()
    assert data is not None
    [metric] = [
        m
        for r in data.resource_metrics
        for s in r.scope_metrics
        for m in s.metrics
        if m.name == "mytube.transcoding.duration"
    ]
    points = [p for p in metric.data.data_points if isinstance(p, HistogramDataPoint)]
    assert {dict(p.attributes or {})["outcome"]: p.count for p in points} == {"dead": 1, "done": 1}
    assert metric.unit == "s"
    await drain(rabbitmq_url, "transcoding.dlq")
