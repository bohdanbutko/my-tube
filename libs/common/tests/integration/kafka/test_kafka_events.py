import asyncio
import json
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker, KafkaEventConsumer, UnknownEventType
from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration

REGISTERED = "mytube.auth.UserRegistered"
EMAIL_CHANGED = "mytube.auth.UserEmailChanged"
SCHEMAS = {
    REGISTERED: json.dumps(
        {
            "type": "record",
            "name": "UserRegistered",
            "namespace": "mytube.auth",
            "fields": [{"name": "user_id", "type": "string"}, {"name": "email", "type": "string"}],
        }
    ),
    EMAIL_CHANGED: json.dumps(
        {
            "type": "record",
            "name": "UserEmailChanged",
            "namespace": "mytube.auth",
            "fields": [{"name": "user_id", "type": "string"}, {"name": "new_email", "type": "string"}],
        }
    ),
}


def registered(user_id: str = "user-1") -> EventEnvelope:
    return EventEnvelope.create(REGISTERED, "auth", user_id, {"user_id": user_id, "email": "a@example.com"})


def email_changed(user_id: str = "user-1") -> EventEnvelope:
    return EventEnvelope.create(EMAIL_CHANGED, "auth", user_id, {"user_id": user_id, "new_email": "b@example.com"})


def register_all(stack: KafkaStack, topic: str) -> None:
    for name, schema in SCHEMAS.items():
        stack.register_schema(f"{topic}-{name}", schema)


class Received:
    """A handler that remembers what it got."""

    def __init__(self) -> None:
        self.envelopes: list[EventEnvelope] = []

    async def __call__(self, envelope: EventEnvelope) -> None:
        self.envelopes.append(envelope)


async def until(condition: Callable[[], bool], timeout: float = 30) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.05)


@asynccontextmanager
async def publishing(stack: KafkaStack) -> AsyncGenerator[KafkaEventBroker]:
    broker = KafkaEventBroker(stack.bootstrap_servers, stack.registry_url, SCHEMAS)
    try:
        yield broker
    finally:
        await broker.close()


def consumer_of(
    stack: KafkaStack, topic: str, handlers: Mapping, group_id: str | None = None, **options
) -> KafkaEventConsumer:
    return KafkaEventConsumer(
        stack.bootstrap_servers,
        stack.registry_url,
        group_id or f"group-{uuid4().hex[:8]}",
        [topic],
        handlers,
        poll_timeout=0.2,
        **options,
    )


@asynccontextmanager
async def consuming(consumer: KafkaEventConsumer) -> AsyncGenerator[None]:
    stop = asyncio.Event()
    running = asyncio.create_task(consumer.run(stop))
    try:
        yield
    finally:
        stop.set()
        await asyncio.wait_for(running, timeout=15)


async def test_an_event_arrives_as_the_same_envelope(kafka_stack: KafkaStack, topic: str):
    register_all(kafka_stack, topic)
    received = Received()
    event = registered()

    async with publishing(kafka_stack) as broker, consuming(consumer_of(kafka_stack, topic, {REGISTERED: received})):
        await broker.publish(topic, event)
        await until(lambda: len(received.envelopes) == 1)

    assert received.envelopes == [event]


async def test_several_event_types_of_one_topic_reach_their_own_handlers(kafka_stack: KafkaStack, topic: str):
    register_all(kafka_stack, topic)
    on_registered, on_email_changed = Received(), Received()
    first, second = registered(), email_changed()
    handlers = {REGISTERED: on_registered, EMAIL_CHANGED: on_email_changed}

    async with publishing(kafka_stack) as broker, consuming(consumer_of(kafka_stack, topic, handlers)):
        await broker.publish(topic, first)
        await broker.publish(topic, second)
        await until(lambda: len(on_registered.envelopes) == 1 and len(on_email_changed.envelopes) == 1)

    assert on_registered.envelopes == [first]
    assert on_email_changed.envelopes == [second]


async def test_a_type_without_a_handler_is_skipped_and_the_next_event_is_still_handled(
    kafka_stack: KafkaStack, topic: str
):
    register_all(kafka_stack, topic)
    received = Received()
    wanted = email_changed()

    async with publishing(kafka_stack) as broker, consuming(consumer_of(kafka_stack, topic, {EMAIL_CHANGED: received})):
        await broker.publish(topic, registered())
        await broker.publish(topic, wanted)
        await until(lambda: len(received.envelopes) == 1)

    assert received.envelopes == [wanted]


async def test_a_consumer_reads_with_its_own_schema_and_needs_only_the_fields_it_uses(
    kafka_stack: KafkaStack, topic: str
):
    register_all(kafka_stack, topic)
    received = Received()
    # fewer fields than the writer has (no email) and a new one with a default
    reader = json.dumps(
        {
            "type": "record",
            "name": "UserRegistered",
            "namespace": "mytube.auth",
            "fields": [{"name": "user_id", "type": "string"}, {"name": "locale", "type": "string", "default": "en"}],
        }
    )
    consumer = consumer_of(kafka_stack, topic, {REGISTERED: received}, reader_schemas={REGISTERED: reader})

    async with publishing(kafka_stack) as broker, consuming(consumer):
        await broker.publish(topic, registered())
        await until(lambda: len(received.envelopes) == 1)

    assert received.envelopes[0].payload == {"user_id": "user-1", "locale": "en"}


async def test_nothing_is_sent_for_a_type_without_a_schema_a_payload_that_does_not_fit_or_an_unregistered_schema(
    kafka_stack: KafkaStack, topic: str
):
    kafka_stack.register_schema(f"{topic}-{REGISTERED}", SCHEMAS[REGISTERED])  # the second type is not registered
    unknown = EventEnvelope.create("mytube.auth.Unknown", "auth", "user-1", {})
    misfit = EventEnvelope.create(REGISTERED, "auth", "user-1", {"user_id": "user-1"})  # no email

    async with publishing(kafka_stack) as broker:
        with pytest.raises(UnknownEventType):
            await broker.publish(topic, unknown)
        with pytest.raises(Exception, match="email"):
            await broker.publish(topic, misfit)
        with pytest.raises(Exception, match=EMAIL_CHANGED):
            await broker.publish(topic, email_changed())

    assert kafka_stack.message_count(topic) == 0


async def test_an_event_whose_handler_failed_is_delivered_again(kafka_stack: KafkaStack, topic: str):
    register_all(kafka_stack, topic)
    event = registered()
    group_id = f"group-{uuid4().hex[:8]}"

    async def failing(envelope: EventEnvelope) -> None:
        raise RuntimeError("the handler failed")

    async with publishing(kafka_stack) as broker:
        await broker.publish(topic, event)
        with pytest.raises(RuntimeError, match="the handler failed"):
            failing_consumer = consumer_of(kafka_stack, topic, {REGISTERED: failing}, group_id)
            await asyncio.wait_for(failing_consumer.run(asyncio.Event()), 30)

    received = Received()
    async with consuming(consumer_of(kafka_stack, topic, {REGISTERED: received}, group_id)):
        await until(lambda: len(received.envelopes) == 1)

    assert received.envelopes == [event]
