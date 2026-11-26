import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence

from confluent_kafka import KafkaException, Message
from confluent_kafka.aio import AIOConsumer
from confluent_kafka.schema_registry import AsyncSchemaRegistryClient
from confluent_kafka.schema_registry.avro import AsyncAvroDeserializer
from confluent_kafka.serialization import MessageField, SerializationContext, SerializationError
from opentelemetry import metrics, trace
from opentelemetry.metrics import MeterProvider
from opentelemetry.trace import SpanKind, TracerProvider

from mytube_common.events import EventEnvelope
from mytube_common.events.envelope import InvalidEnvelope
from mytube_common.kafka.dead_letters import DeadLetters, RetryPolicy, header_bytes
from mytube_common.kafka.security import client_config
from mytube_common.tracing import context_of

Handler = Callable[[EventEnvelope], Awaitable[None]]


# A message that is not what it should be (not a valid envelope, not Avro): trying again gives the same.
UNREADABLE = (InvalidEnvelope, SerializationError)


class KafkaEventConsumer:
    """Reads the topics with its own consumer group and hands the events to the handlers by their type.

    A type without a handler is skipped before its payload is read. The offset is committed after the handler
    succeeded; a failing handler stops the consumer and the event is delivered again after a restart.

    With a `retry` policy (E2-S8) a handler that fails is tried again, and an event that keeps failing is moved to the
    dead-letter topic `<topic>.dlq` (which must exist) so the consumer goes on with the next one; an error that looks
    like an outage still stops the consumer (see `RetryPolicy`).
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
        retry: RetryPolicy | None = None,
        tracer_provider: TracerProvider | None = None,  # the one of the process, unless a test gives its own
        meter_provider: MeterProvider | None = None,
    ):
        meter = (meter_provider or metrics.get_meter_provider()).get_meter("mytube_common.kafka")
        self._handled = meter.create_counter(
            "mytube.events.handled",
            unit="{event}",
            description="Events a consumer is done with, by what became of them",
        )
        self._retried = meter.create_counter(
            "mytube.events.retried",
            unit="{attempt}",
            description="Attempts to handle an event that failed and were repeated",
        )
        self._tracer = (tracer_provider or trace.get_tracer_provider()).get_tracer("mytube_common.kafka")
        self._config = client_config(
            bootstrap_servers, {"group.id": group_id, "auto.offset.reset": "earliest", "enable.auto.commit": False}
        )
        self._registry_url = registry_url
        self._topics = list(topics)
        self._handlers = handlers
        self._reader_schemas = reader_schemas or {}
        self._poll_timeout = poll_timeout
        self._retry = retry
        self._dead_letters = DeadLetters(bootstrap_servers, group_id) if retry else None

    async def run(self, stop: asyncio.Event) -> None:
        registry = AsyncSchemaRegistryClient({"url": self._registry_url})
        consumer = AIOConsumer(self._config)
        deserializers: dict[str | None, AsyncAvroDeserializer] = {}

        async def deliver(message: Message) -> None:
            headers = header_bytes(message)
            event_type = headers.get("ce_type", b"").decode()
            handler = self._handlers.get(event_type)
            if not handler:
                return
            reader = self._reader_schemas.get(event_type)
            if reader not in deserializers:
                # the library finishes the construction asynchronously, which the type checker cannot see
                deserializers[reader] = await AsyncAvroDeserializer(registry, reader)  # ty: ignore[invalid-await]
            payload = await deserializers[reader](
                message.value(), SerializationContext(message.topic() or "", MessageField.VALUE)
            )
            assert isinstance(payload, dict)  # an Avro record without a custom from_dict
            key = (message.key() or b"").decode()
            envelope = EventEnvelope.from_headers(headers, key=key, payload=payload)
            attributes = {
                "messaging.system": "kafka",
                "messaging.destination.name": message.topic() or "",
                "messaging.message.id": str(envelope.id),
            }
            # The handler runs in a span that continues the trace of the event: what it does is in the trace too.
            with self._tracer.start_as_current_span(
                f"{event_type} process",
                context=context_of(envelope.traceparent),
                kind=SpanKind.CONSUMER,
                attributes=attributes,
            ):
                await handler(envelope)

        try:
            await consumer.subscribe(self._topics)
            while not stop.is_set():
                message = await consumer.poll(self._poll_timeout)
                if message is None:
                    continue
                if error := message.error():
                    raise KafkaException(error)
                await self._settle(message, deliver)
                await consumer.commit(message=message, asynchronous=False)
        finally:
            await consumer.close()
            await registry.aclose()

    async def _settle(self, message: Message, deliver: Callable[[Message], Awaitable[None]]) -> None:
        """Delivers the message; with a retry policy, tries again and in the end gives up on a poison."""
        attributes = {"topic": message.topic() or "", "type": header_bytes(message).get("ce_type", b"").decode()}
        attempts = 0
        while True:
            attempts += 1
            try:
                await deliver(message)
                self._handled.add(1, {**attributes, "result": "handled"})
                return
            except Exception as error:
                if self._retry is None or self._dead_letters is None or self._retry.is_transient(error):
                    raise
                if isinstance(error, UNREADABLE) or attempts >= self._retry.max_attempts:
                    await self._dead_letters.send(message, error, attempts)
                    self._handled.add(1, {**attributes, "result": "dead_lettered"})
                    return
                self._retried.add(1, attributes)
                await asyncio.sleep(self._retry.delay * 2 ** (attempts - 1))
