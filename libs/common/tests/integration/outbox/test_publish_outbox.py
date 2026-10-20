import asyncio
import json
from uuid import uuid4

import pytest
from sqlalchemy import Table
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventConsumer
from mytube_common.outbox import OutboxPublisherConfig, publish_outbox_until, save_event
from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration

EVENT_TYPE = "mytube.auth.UserRegistered"
SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "UserRegistered",
        "namespace": "mytube.auth",
        "fields": [{"name": "user_id", "type": "string"}, {"name": "email", "type": "string"}],
    }
)


async def test_an_event_saved_in_the_outbox_reaches_kafka_and_the_publisher_stops_when_asked(
    engine: AsyncEngine, outbox: Table, postgres_url: str, kafka_stack: KafkaStack, topic: str
):
    kafka_stack.register_schema(f"{topic}-{EVENT_TYPE}", SCHEMA)
    event = EventEnvelope.create(EVENT_TYPE, "auth", "user-1", {"user_id": "user-1", "email": "a@example.com"})
    async with AsyncSession(engine) as session:
        await save_event(session, topic, event)
        await session.commit()
    received: list[EventEnvelope] = []

    async def handle(envelope: EventEnvelope) -> None:
        received.append(envelope)

    consumer = KafkaEventConsumer(
        kafka_stack.bootstrap_servers,
        kafka_stack.registry_url,
        f"group-{uuid4().hex[:8]}",
        [topic],
        {EVENT_TYPE: handle},
    )
    stop_publisher, stop_consumer = asyncio.Event(), asyncio.Event()
    publisher = asyncio.create_task(
        publish_outbox_until(
            stop_publisher,
            OutboxPublisherConfig(
                database_url=postgres_url,
                bootstrap_servers=kafka_stack.bootstrap_servers,
                registry_url=kafka_stack.registry_url,
                schemas={EVENT_TYPE: SCHEMA},
                interval=0.1,
            ),
        )
    )
    consuming = asyncio.create_task(consumer.run(stop_consumer))

    async with asyncio.timeout(60):
        while not received:
            await asyncio.sleep(0.1)
    stop_publisher.set()
    stop_consumer.set()
    await asyncio.wait_for(publisher, timeout=15)
    await asyncio.wait_for(consuming, timeout=15)

    assert received == [event]
