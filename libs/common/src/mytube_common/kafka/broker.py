import asyncio
from collections.abc import Mapping

from confluent_kafka import KafkaException, Producer
from confluent_kafka.schema_registry import AsyncSchemaRegistryClient, topic_record_subject_name_strategy
from confluent_kafka.schema_registry.avro import AsyncAvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext

from mytube_common.events import EventEnvelope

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


class KafkaEventBroker:
    """Publishes an event to Kafka: the attributes as `ce_*` headers, the key as the key, the payload as Avro."""

    def __init__(self, bootstrap_servers: str, registry_url: str, schemas: Mapping[str, str]):
        self._schemas = schemas  # by the full record name, see `load_schemas`
        self._registry = AsyncSchemaRegistryClient({"url": registry_url})
        self._producer = Producer({"bootstrap.servers": bootstrap_servers, "enable.idempotence": True})
        self._serializers: dict[str, AsyncAvroSerializer] = {}

    async def publish(self, topic: str, envelope: EventEnvelope) -> None:
        serializer = await self._serializer(envelope.type)
        value = await serializer(dict(envelope.payload), SerializationContext(topic, MessageField.VALUE))

        loop = asyncio.get_running_loop()
        delivered = loop.create_future()

        def on_delivery(error, _message) -> None:  # runs in the thread of librdkafka
            loop.call_soon_threadsafe(settle_delivery, delivered, error)

        self._producer.produce(
            topic,
            value=value,
            key=envelope.key.encode(),
            headers=list(envelope.to_headers().items()),
            on_delivery=on_delivery,
        )
        # ponytail: one event at a time, as the outbox publisher publishes them; batch if throughput matters
        if await loop.run_in_executor(None, self._producer.flush, DELIVERY_TIMEOUT):
            raise TimeoutError(f"the event {envelope.id} was not delivered in {DELIVERY_TIMEOUT} seconds")
        await delivered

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
