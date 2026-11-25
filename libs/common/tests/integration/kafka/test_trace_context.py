import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import NoOpTracerProvider, SpanKind
from test_kafka_events import REGISTERED, SCHEMAS, consumer_of, consuming, register_all, registered, until

from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration


async def test_publishing_and_handling_an_event_are_spans_of_the_trace_that_made_it(
    kafka_stack: KafkaStack, topic: str
):
    register_all(kafka_stack, topic)
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    inside_handler: list[trace.SpanContext] = []

    async def handler(envelope: EventEnvelope) -> None:
        inside_handler.append(trace.get_current_span().get_span_context())

    broker = KafkaEventBroker(
        kafka_stack.bootstrap_servers, kafka_stack.registry_url, SCHEMAS, tracer_provider=provider
    )
    consumer = consumer_of(kafka_stack, topic, {REGISTERED: handler}, tracer_provider=provider)
    try:
        async with consuming(consumer):
            with provider.get_tracer("test").start_as_current_span("request") as request:
                event = registered()  # made in the request: it carries its trace context
            await broker.publish(topic, event)
            await until(lambda: len(inside_handler) == 1)
    finally:
        await broker.close()

    spans = {span.name: span for span in exporter.get_finished_spans()}
    publish, process = spans[f"{topic} publish"], spans[f"{REGISTERED} process"]
    assert (publish.kind, process.kind) == (SpanKind.PRODUCER, SpanKind.CONSUMER)
    request_context = request.get_span_context()
    assert {s.context.trace_id for s in (publish, process)} == {request_context.trace_id}
    assert publish.parent is not None and publish.parent.span_id == request_context.span_id
    assert process.parent is not None and process.parent.span_id == publish.context.span_id
    assert inside_handler[0].span_id == process.context.span_id  # the handler runs inside its span


async def test_an_event_without_a_trace_context_starts_a_trace_in_the_consumer(kafka_stack: KafkaStack, topic: str):
    register_all(kafka_stack, topic)
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    seen: list[EventEnvelope] = []

    async def handler(envelope: EventEnvelope) -> None:
        seen.append(envelope)

    # a publisher that does no tracing, whatever the provider of the process is
    broker = KafkaEventBroker(
        kafka_stack.bootstrap_servers, kafka_stack.registry_url, SCHEMAS, tracer_provider=NoOpTracerProvider()
    )
    try:
        async with consuming(consumer_of(kafka_stack, topic, {REGISTERED: handler}, tracer_provider=provider)):
            await broker.publish(topic, registered())
            await until(lambda: len(seen) == 1)
    finally:
        await broker.close()

    [process] = [s for s in exporter.get_finished_spans() if isinstance(s, ReadableSpan)]
    assert process.name == f"{REGISTERED} process" and process.parent is None
