import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence

from confluent_kafka import KafkaException
from confluent_kafka.aio import AIOConsumer
from confluent_kafka.schema_registry import AsyncSchemaRegistryClient
from confluent_kafka.schema_registry.avro import AsyncAvroDeserializer
from confluent_kafka.serialization import MessageField, SerializationContext

from mytube_common.events import EventEnvelope

Handler = Callable[[EventEnvelope], Awaitable[None]]


class KafkaEventConsumer:
    """Reads the topics with its own consumer group and hands the events to the handlers by their type.

    A type without a handler is skipped before its payload is read. The offset is committed after the handler
    succeeded; a failing handler stops the consumer and the event is delivered again after a restart.
    """

    def __init__(
        self,
        bootstrap_servers: str,
        registry_url: str,
        group_id: str,
        topics: Sequence[str],
        handlers: Mapping[str, Handler],  # by the full record name, e.g. mytube.auth.UserRegistered
        reader_schemas: Mapping[str, str] | None = None,  # a consumer may read with its own schema of a type
        poll_timeout: float = 1.0,
    ):
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
        self._registry_url = registry_url
        self._topics = list(topics)
        self._handlers = handlers
        self._reader_schemas = reader_schemas or {}
        self._poll_timeout = poll_timeout

    async def run(self, stop: asyncio.Event) -> None:
        registry = AsyncSchemaRegistryClient({"url": self._registry_url})
        consumer = AIOConsumer(self._config)
        deserializers: dict[str | None, AsyncAvroDeserializer] = {}
        try:
            await consumer.subscribe(self._topics)
            while not stop.is_set():
                message = await consumer.poll(self._poll_timeout)
                if message is None:
                    continue
                if error := message.error():
                    raise KafkaException(error)
                headers = {name: value for name, value in message.headers() or [] if value is not None}
                event_type = headers.get("ce_type", b"").decode()
                handler = self._handlers.get(event_type)
                if handler:
                    reader = self._reader_schemas.get(event_type)
                    if reader not in deserializers:
                        # the library finishes the construction asynchronously, which the type checker cannot see
                        deserializers[reader] = await AsyncAvroDeserializer(registry, reader)  # ty: ignore[invalid-await]
                    payload = await deserializers[reader](
                        message.value(), SerializationContext(message.topic(), MessageField.VALUE)
                    )
                    assert isinstance(payload, dict)  # an Avro record without a custom from_dict
                    key = (message.key() or b"").decode()
                    await handler(EventEnvelope.from_headers(headers, key=key, payload=payload))
                await consumer.commit(message=message, asynchronous=False)
        finally:
            await consumer.close()
            await registry.aclose()
