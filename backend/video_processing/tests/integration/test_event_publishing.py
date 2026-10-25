import asyncio
from pathlib import Path
from uuid import uuid4, uuid7

import pytest
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventConsumer, load_schemas
from mytube_common.outbox import OutboxPublisherConfig, publish_outbox_until
from mytube_common.testing.kafka import KafkaStack
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.domain.events import FailureReason, Rendition, VideoFailed, VideoReady

pytestmark = pytest.mark.integration

TOPIC = "video-processing"
SCHEMAS = Path(__file__).parents[2] / "schemas" / TOPIC


async def test_the_events_of_the_result_reach_video_processing_through_the_outbox_with_their_schemas(
    database_url: str, engine: AsyncEngine, kafka_stack: KafkaStack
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
        {name: handle for name in schemas},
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
    ready, failed = uuid7(), uuid7()
    async with PostgresUnitOfWork(async_sessionmaker(engine, expire_on_commit=False)) as uow:
        uow.events.add(
            VideoReady(
                ready,
                "processed-videos",
                f"{ready}/hls/master.m3u8",
                f"{ready}/preview.jpg",
                12.5,
                (Rendition("1080p", 1920, 1080, 5_000_000, f"{ready}/hls/1080p/index.m3u8"),),
            )
        )
        uow.events.add(VideoFailed(failed, FailureReason.NOT_A_VIDEO, "the file has no video stream"))
        await uow.commit()

    async with asyncio.timeout(60):
        while len(received) < 2:
            await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(asyncio.gather(publisher, consuming), timeout=20)

    by_type = {e.type: e for e in received}
    assert by_type["mytube.video_processing.VideoReady"].key == str(ready)
    assert by_type["mytube.video_processing.VideoReady"].payload["renditions"][0]["height"] == 1080
    assert by_type["mytube.video_processing.VideoFailed"].payload["reason"] == "not_a_video"
