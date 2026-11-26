import asyncio
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from confluent_kafka import KafkaException, Producer
from confluent_kafka.schema_registry import AsyncSchemaRegistryClient, topic_record_subject_name_strategy
from confluent_kafka.schema_registry.avro import AsyncAvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext
from opentelemetry import trace
from opentelemetry.trace import SpanKind, TracerProvider

from mytube_common.events import EventEnvelope
from mytube_common.kafka.security import client_config
from mytube_common.tracing import context_of, current_traceparent

DELIVERY_TIMEOUT = 30

# Schemas are registered by an explicit step (CI or deploy), never by the service itself (0032).
SERIALIZER_CONFIG = {
    "auto.register.schemas": False,
    "use.latest.version": True,
    "subject.name.strategy": topic_record_subject_name_strategy,
}


class UnknownEventType(Exception):
    """The service has no schema for this event type."""


def settle_delivery(future: asyncio.Future[None], error: object) -> None:
    """Answer the waiting publisher; Kafka may answer after the publisher gave up (it was cancelled on shutdown)."""
    if future.done():
        return
    if error:
        future.set_exception(KafkaException(error))
    else:
        future.set_result(None)


async def produce_and_wait(producer: Producer, topic: str, what: str, **message: Any) -> None:
    """Sends one message and returns when Kafka has acknowledged it; `what` names it in the error of a timeout."""
    loop = asyncio.get_running_loop()
    delivered = loop.create_future()

    def on_delivery(error, _message) -> None:  # runs in the thread of librdkafka
        loop.call_soon_threadsafe(settle_delivery, delivered, error)

    producer.produce(topic, on_delivery=on_delivery, **message)
    # ponytail: one message at a time, as the outbox publisher publishes them; batch if throughput matters
    if await loop.run_in_executor(None, producer.flush, DELIVERY_TIMEOUT):
        raise TimeoutError(f"{what} was not delivered in {DELIVERY_TIMEOUT} seconds")
    await delivered


class KafkaEventBroker:
    """Publishes an event to Kafka: the attributes as `ce_*` headers, the key as the key, the payload as Avro."""

    def __init__(
        self,
        bootstrap_servers: str,
        registry_url: str,
        schemas: Mapping[str, str],
        tracer_provider: TracerProvider | None = None,  # the one of the process, unless a test gives its own
    ):
        self._tracer = (tracer_provider or trace.get_tracer_provider()).get_tracer("mytube_common.kafka")
        self._schemas = schemas  # by the full record name, see `load_schemas`
        self._registry = AsyncSchemaRegistryClient({"url": registry_url})
        self._producer = Producer(client_config(bootstrap_servers, {"enable.idempotence": True}))
        self._serializers: dict[str, AsyncAvroSerializer] = {}

    async def publish(self, topic: str, envelope: EventEnvelope) -> None:
        """Publishes the event inside a span of the trace it was made in, and passes that span on in the headers, so the
        consumer continues the same trace."""
        attributes = {
            "messaging.system": "kafka",
            "messaging.destination.name": topic,
            "messaging.message.id": str(envelope.id),
        }
        with self._tracer.start_as_current_span(
            f"{topic} publish", context=context_of(envelope.traceparent), kind=SpanKind.PRODUCER, attributes=attributes
        ):
            await self._publish(topic, replace(envelope, traceparent=current_traceparent()))

    async def _publish(self, topic: str, envelope: EventEnvelope) -> None:
        serializer = await self._serializer(envelope.type)
        value = await serializer(dict(envelope.payload), SerializationContext(topic, MessageField.VALUE))
        await produce_and_wait(
            self._producer,
            topic,
            f"the event {envelope.id}",
            value=value,
            key=envelope.key.encode(),
            headers=list(envelope.to_headers().items()),
        )

    async def close(self) -> None:
        await asyncio.get_running_loop().run_in_executor(None, self._producer.flush, DELIVERY_TIMEOUT)
        await self._registry.aclose()

    async def _serializer(self, event_type: str) -> AsyncAvroSerializer:
        if event_type not in self._serializers:
            if event_type not in self._schemas:
                raise UnknownEventType(event_type)
            # the library finishes the construction asynchronously, which the type checker cannot see
            self._serializers[event_type] = await AsyncAvroSerializer(  # ty: ignore[invalid-await]
                self._registry, self._schemas[event_type], conf=SERIALIZER_CONFIG
            )
        return self._serializers[event_type]
