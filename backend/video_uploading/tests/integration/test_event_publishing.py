import asyncio
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from flow_support import SIZE, send_parts, start
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventConsumer, load_schemas
from mytube_common.outbox import OutboxPublisherConfig, publish_outbox_until
from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration

TOPIC = "video-uploads"
SCHEMAS = Path(__file__).parents[2] / "schemas" / TOPIC


async def test_after_the_confirmation_the_event_appears_in_video_uploads(
    client: httpx.AsyncClient, database_url: str, kafka_stack: KafkaStack
):
    kafka_stack.create_topic(TOPIC)
    schemas = load_schemas(SCHEMAS)
    for name, schema in schemas.items():  # what `mise run schemas-register` does for the real registry
        kafka_stack.register_schema(f"{TOPIC}-{name}", schema)
    received: list[EventEnvelope] = []

    async def handle(envelope: EventEnvelope) -> None:
        received.append(envelope)

    consumer = KafkaEventConsumer(
        kafka_stack.bootstrap_servers,
        kafka_stack.registry_url,
        f"group-{uuid4().hex[:8]}",
        [TOPIC],
        {"mytube.video_uploading.VideoUploaded": handle},
    )
    stop = asyncio.Event()
    publisher = asyncio.create_task(
        publish_outbox_until(
            stop,
            OutboxPublisherConfig(
                database_url=database_url,
                bootstrap_servers=kafka_stack.bootstrap_servers,
                registry_url=kafka_stack.registry_url,
                schemas=schemas,
                interval=0.1,
            ),
        )
    )
    consuming = asyncio.create_task(consumer.run(stop))
    video_id = (await start(client))["video_id"]
    await send_parts(client, video_id, [1, 2, 3])

    await client.post(f"/uploads/{video_id}/complete")

    async with asyncio.timeout(60):
        while not received:
            await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(asyncio.gather(publisher, consuming), timeout=20)

    (envelope,) = received
    assert (envelope.type, envelope.source, envelope.key) == (
        "mytube.video_uploading.VideoUploaded",
        "video_uploading",
        video_id,
    )
    assert envelope.payload["video_id"] == video_id
    assert envelope.payload["size"] == SIZE
    assert envelope.payload["object_key"] == f"{video_id}/source"
