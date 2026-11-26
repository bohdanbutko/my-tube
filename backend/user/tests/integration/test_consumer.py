import asyncio
import contextlib
import json
from collections.abc import Callable
from uuid import uuid7

import pytest
from confluent_kafka import KafkaException
from db_helpers import rows
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack
from sqlalchemy.ext.asyncio import AsyncEngine

from user.adapters.outbound.postgres.tables import profiles
from user.consumer import run_consumer
from user.settings import ConsumerSettings

pytestmark = pytest.mark.integration

IDENTITY = "identity-events"
REGISTERED = "mytube.auth.UserRegistered"
WRITER_SCHEMAS = {
    REGISTERED: json.dumps(
        {
            "type": "record",
            "name": "UserRegistered",
            "namespace": "mytube.auth",
            "fields": [{"name": "user_id", "type": "string"}, {"name": "email", "type": "string"}],
        }
    )
}


def registered(user_id: str) -> EventEnvelope:
    return EventEnvelope.create(REGISTERED, "auth", user_id, {"user_id": user_id, "email": f"{user_id}@example.com"})


def ensure_topics(kafka_stack: KafkaStack, *names: str) -> None:
    """The Kafka of the run is shared by the tests of the file: a topic an earlier test made is there already."""
    for name in names:
        with contextlib.suppress(KafkaException):
            kafka_stack.create_topic(name)


async def until(condition: Callable[[], object], timeout: float = 60) -> None:
    async with asyncio.timeout(timeout):
        while not await _truthy(condition()):
            await asyncio.sleep(0.1)


async def _truthy(value: object) -> bool:
    return bool(await value) if asyncio.iscoroutine(value) else bool(value)


async def _user_ids_are(engine: AsyncEngine, expected: set[str]) -> bool:
    return {str(row["user_id"]) for row in await rows(engine, profiles)} == expected


async def test_every_user_gets_a_profile_also_those_who_signed_up_before_the_service_ran_and_twice_is_once(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine
):
    ensure_topics(kafka_stack, IDENTITY, f"{IDENTITY}.dlq")
    kafka_stack.register_schema(f"{IDENTITY}-{REGISTERED}", WRITER_SCHEMAS[REGISTERED])
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    early, late = str(uuid7()), str(uuid7())
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    await broker.publish(IDENTITY, registered(early))  # signed up before the service existed
    consumer = asyncio.create_task(run_consumer(settings, stop))
    try:
        await until(lambda: _user_ids_are(engine, {early}))
        await broker.publish(IDENTITY, registered(late))
        await broker.publish(IDENTITY, registered(late))
        await until(lambda: _user_ids_are(engine, {early, late}))
        await asyncio.sleep(1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    assert len(await rows(engine, profiles)) == 2


async def test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine
):
    ensure_topics(kafka_stack, IDENTITY, f"{IDENTITY}.dlq")
    kafka_stack.register_schema(f"{IDENTITY}-{REGISTERED}", WRITER_SCHEMAS[REGISTERED])
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    fine = str(uuid7())
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    try:
        await broker.publish(
            IDENTITY, registered("not an id")
        )  # nothing a handler can make of it, however often it tries
        await broker.publish(IDENTITY, registered(fine))
        await until(lambda: _user_ids_are(engine, {fine}))
        await until(lambda: kafka_stack.message_count(f"{IDENTITY}.dlq") == 1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)
