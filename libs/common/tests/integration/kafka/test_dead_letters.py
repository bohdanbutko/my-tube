import asyncio
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, Message, Producer
from metrics_support import meters, points
from test_kafka_events import (
    REGISTERED,
    Received,
    consumer_of,
    consuming,
    publishing,
    register_all,
    registered,
    until,
)

from mytube_common.events import EventEnvelope
from mytube_common.kafka import RetryPolicy
from mytube_common.kafka.dead_letters import header_bytes
from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration

FAST = RetryPolicy(max_attempts=3, delay=0.01)


def read_all(stack: KafkaStack, topic: str, count: int, timeout: float = 30) -> list[Message]:
    """The first `count` messages of a topic, read from its start by a group of its own."""
    consumer = Consumer(
        {"bootstrap.servers": stack.bootstrap_servers, "group.id": uuid4().hex, "auto.offset.reset": "earliest"}
    )
    consumer.subscribe([topic])
    messages: list[Message] = []
    deadline = time.monotonic() + timeout
    try:
        while len(messages) < count and time.monotonic() < deadline:
            message = consumer.poll(0.5)
            if message is not None and not message.error():
                messages.append(message)
    finally:
        consumer.close()
    return messages


def headers_of(message: Message) -> dict[str, str]:
    return {name: value.decode() for name, value in header_bytes(message).items()}


class Poison:
    """A handler that fails for the events of one user, `fail_times` times (always when it is None)."""

    def __init__(self, user: str, fail_times: int | None = None) -> None:
        self._user, self._fail_times = user, fail_times
        self.attempts = 0
        self.handled: list[EventEnvelope] = []

    async def __call__(self, envelope: EventEnvelope) -> None:
        if envelope.payload["user_id"] == self._user:
            self.attempts += 1
            if self._fail_times is None or self.attempts <= self._fail_times:
                raise ValueError("this event cannot be handled")
        self.handled.append(envelope)


@asynccontextmanager
async def with_dead_letters(stack: KafkaStack, topic: str, handler: Callable) -> AsyncGenerator[None]:
    register_all(stack, topic)
    stack.create_topic(f"{topic}.dlq")
    consumer = consumer_of(stack, topic, {REGISTERED: handler}, retry=FAST)
    async with consuming(consumer):
        yield


async def test_a_poison_event_is_tried_a_few_times_then_goes_to_the_dead_letter_topic_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, topic: str
):
    handler = Poison("poison")
    async with with_dead_letters(kafka_stack, topic, handler), publishing(kafka_stack) as broker:
        await broker.publish(topic, registered("poison"))
        await broker.publish(topic, registered("fine"))
        await until(lambda: [e.payload["user_id"] for e in handler.handled] == ["fine"])

    assert handler.attempts == FAST.max_attempts
    [dead] = read_all(kafka_stack, f"{topic}.dlq", 1)
    headers = headers_of(dead)
    assert dead.key() == b"poison"
    assert headers["ce_type"] == REGISTERED  # the message is kept as it came, so it can be sent again
    assert headers["dlq_source_topic"] == topic
    assert headers["dlq_attempts"] == str(FAST.max_attempts)
    assert "ValueError" in headers["dlq_error"] and "this event cannot be handled" in headers["dlq_error"]
    assert {"dlq_source_partition", "dlq_source_offset", "dlq_consumer_group", "dlq_time"} <= headers.keys()


async def test_an_event_that_fails_less_often_than_the_attempts_is_handled_and_goes_nowhere(
    kafka_stack: KafkaStack, topic: str
):
    handler = Poison("flaky", fail_times=2)
    async with with_dead_letters(kafka_stack, topic, handler), publishing(kafka_stack) as broker:
        await broker.publish(topic, registered("flaky"))
        await until(lambda: len(handler.handled) == 1)

    assert handler.attempts == 3
    assert kafka_stack.message_count(f"{topic}.dlq") == 0


async def test_a_message_that_cannot_be_read_goes_to_the_dead_letter_topic_at_once_and_the_next_is_handled(
    kafka_stack: KafkaStack, topic: str
):
    received = Received()
    producer = Producer({"bootstrap.servers": kafka_stack.bootstrap_servers})
    producer.produce(topic, value=b"not avro", key=b"x", headers=[("ce_type", REGISTERED.encode())])  # no ce_id
    producer.flush(10)
    async with with_dead_letters(kafka_stack, topic, received), publishing(kafka_stack) as broker:
        await broker.publish(topic, registered("fine"))
        await until(lambda: len(received.envelopes) == 1)

    [dead] = read_all(kafka_stack, f"{topic}.dlq", 1)
    assert dead.value() == b"not avro"
    assert headers_of(dead)["dlq_attempts"] == "1"  # nothing to try again: the message is what it is


async def test_an_outage_is_not_a_poison_the_consumer_stops_and_the_event_stays_where_it_is(
    kafka_stack: KafkaStack, topic: str
):
    register_all(kafka_stack, topic)
    kafka_stack.create_topic(f"{topic}.dlq")

    async def database_is_down(envelope: EventEnvelope) -> None:
        raise ConnectionError("the database is down")

    async with publishing(kafka_stack) as broker:
        await broker.publish(topic, registered())
        consumer = consumer_of(kafka_stack, topic, {REGISTERED: database_is_down}, retry=FAST)
        with pytest.raises(ConnectionError):
            await asyncio.wait_for(consumer.run(asyncio.Event()), 30)

    assert kafka_stack.message_count(f"{topic}.dlq") == 0


async def test_an_error_the_service_names_as_transient_is_not_a_poison_either(kafka_stack: KafkaStack, topic: str):
    register_all(kafka_stack, topic)
    kafka_stack.create_topic(f"{topic}.dlq")

    class Conflict(Exception):
        pass

    async def conflicting(envelope: EventEnvelope) -> None:
        raise Conflict

    policy = RetryPolicy(max_attempts=2, delay=0.01, transient=(Conflict,))
    async with publishing(kafka_stack) as broker:
        await broker.publish(topic, registered())
        consumer = consumer_of(kafka_stack, topic, {REGISTERED: conflicting}, retry=policy)
        with pytest.raises(Conflict):
            await asyncio.wait_for(consumer.run(asyncio.Event()), 30)

    assert kafka_stack.message_count(f"{topic}.dlq") == 0


async def test_what_happened_to_each_event_is_counted(kafka_stack: KafkaStack, topic: str):
    provider, reader = meters()
    handler = Poison("poison")
    register_all(kafka_stack, topic)
    kafka_stack.create_topic(f"{topic}.dlq")
    consumer = consumer_of(kafka_stack, topic, {REGISTERED: handler}, retry=FAST, meter_provider=provider)
    async with consuming(consumer), publishing(kafka_stack) as broker:
        await broker.publish(topic, registered("poison"))
        await broker.publish(topic, registered("fine"))
        await until(lambda: len(handler.handled) == 1 and handler.attempts == FAST.max_attempts)
        await until(lambda: kafka_stack.message_count(f"{topic}.dlq") == 1)

    def counted(name: str) -> dict[str, int]:
        return {a["result"]: n for a, n in points(reader, name)}

    assert counted("mytube.events.handled") == {"handled": 1, "dead_lettered": 1}
    assert [n for _, n in points(reader, "mytube.events.retried")] == [FAST.max_attempts - 1]
