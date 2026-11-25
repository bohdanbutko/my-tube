import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack
from sqlalchemy.ext.asyncio import AsyncEngine

from video_catalog.consumer import run_consumer
from video_catalog.infrastructure.postgres.tables import videos
from video_catalog.settings import ConsumerSettings

pytestmark = pytest.mark.integration

UPLOADS, PROCESSING = "video-uploads", "video-processing"
UPLOADED = "mytube.video_uploading.VideoUploaded"
READY = "mytube.video_processing.VideoReady"
FAILED = "mytube.video_processing.VideoFailed"
READY_AT = datetime(2026, 10, 29, 12, 0, 0, tzinfo=UTC)

# The schemas of the publishers as test fixtures: this service never imports the code of another one.
WRITER_SCHEMAS = {
    UPLOADED: json.dumps(
        {
            "type": "record",
            "name": "VideoUploaded",
            "namespace": "mytube.video_uploading",
            "fields": [
                {"name": "video_id", "type": "string"},
                {"name": "author_id", "type": "string"},
                {"name": "title", "type": "string"},
                {"name": "description", "type": "string", "default": ""},
                {"name": "content_type", "type": "string"},
                {"name": "size", "type": "long"},
                {"name": "bucket", "type": "string"},
                {"name": "object_key", "type": "string"},
            ],
        }
    ),
    READY: json.dumps(
        {
            "type": "record",
            "name": "VideoReady",
            "namespace": "mytube.video_processing",
            "fields": [
                {"name": "video_id", "type": "string"},
                {"name": "bucket", "type": "string"},
                {"name": "master_playlist_key", "type": "string"},
                {"name": "preview_key", "type": "string"},
                {"name": "duration_seconds", "type": "double"},
                {
                    "name": "renditions",
                    "type": {
                        "type": "array",
                        "items": {
                            "type": "record",
                            "name": "Rendition",
                            "fields": [
                                {"name": "name", "type": "string"},
                                {"name": "width", "type": "int"},
                                {"name": "height", "type": "int"},
                                {"name": "bitrate", "type": "long"},
                                {"name": "playlist_key", "type": "string"},
                            ],
                        },
                    },
                },
            ],
        }
    ),
    FAILED: json.dumps(
        {
            "type": "record",
            "name": "VideoFailed",
            "namespace": "mytube.video_processing",
            "fields": [
                {"name": "video_id", "type": "string"},
                {"name": "reason", "type": "string"},
                {"name": "message", "type": "string"},
            ],
        }
    ),
}


def uploaded(video_id: str) -> EventEnvelope:
    payload = {
        "video_id": video_id,
        "author_id": str(uuid7()),
        "title": "Cats",
        "description": "Funny",
        "content_type": "video/mp4",
        "size": 1024,
        "bucket": "raw-videos",
        "object_key": f"{video_id}/source",
    }
    return EventEnvelope.create(UPLOADED, "video_uploading", video_id, payload)


def ready(video_id: str) -> EventEnvelope:
    payload = {
        "video_id": video_id,
        "bucket": "processed-videos",
        "master_playlist_key": f"{video_id}/hls/master.m3u8",
        "preview_key": f"{video_id}/preview.jpg",
        "duration_seconds": 12.5,
        "renditions": [
            {
                "name": "360p",
                "width": 640,
                "height": 360,
                "bitrate": 928_000,
                "playlist_key": f"{video_id}/hls/360p/index.m3u8",
            }
        ],
    }
    return EventEnvelope.create(READY, "video_processing", video_id, payload, time=READY_AT)


def failed(video_id: str) -> EventEnvelope:
    payload = {"video_id": video_id, "reason": "not_a_video", "message": "no video stream"}
    return EventEnvelope.create(FAILED, "video_processing", video_id, payload)


async def until(condition: Callable[[], object], timeout: float = 60) -> None:
    async with asyncio.timeout(timeout):
        while not await _truthy(condition()):
            await asyncio.sleep(0.1)


async def _truthy(value: object) -> bool:
    return bool(await value) if asyncio.iscoroutine(value) else bool(value)


async def _video(engine: AsyncEngine, video_id: str):
    return next((r for r in await rows(engine, videos) if str(r["video_id"]) == video_id), None)


async def test_the_events_of_the_two_topics_build_the_videos_whichever_comes_first_and_however_many_times(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine
):
    for topic in (UPLOADS, PROCESSING):
        kafka_stack.create_topic(topic)
    for event_type, schema in WRITER_SCHEMAS.items():
        topic = UPLOADS if event_type == UPLOADED else PROCESSING
        kafka_stack.register_schema(f"{topic}-{event_type}", schema)
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    first, second, third = (str(uuid7()) for _ in range(3))
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    try:
        # the first video: processed before the upload event is read
        await broker.publish(PROCESSING, ready(first))
        await until(lambda: _video(engine, first))
        await broker.publish(UPLOADS, uploaded(first))
        # the second: the upload twice, then a failure
        await broker.publish(UPLOADS, uploaded(second))
        await broker.publish(UPLOADS, uploaded(second))
        await broker.publish(PROCESSING, failed(second))
        # the third: ready, and then a failure that must change nothing
        await broker.publish(UPLOADS, uploaded(third))
        await broker.publish(PROCESSING, ready(third))
        await broker.publish(PROCESSING, failed(third))
        await until(lambda: _settled(engine, first, second, third))
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    by_id = {str(r["video_id"]): r for r in await rows(engine, videos)}
    assert set(by_id) == {first, second, third}
    for video_id in (first, third):
        row = by_id[video_id]
        assert (row["status"], row["title"], row["description"]) == ("ready", "Cats", "Funny")
        assert (row["master_playlist_key"], row["ready_at"]) == (f"{video_id}/hls/master.m3u8", READY_AT)
        assert row["renditions"][0]["name"] == "360p"
    assert (by_id[second]["status"], by_id[second]["failure_reason"], by_id[second]["title"]) == (
        "failed",
        "not_a_video",
        "Cats",
    )


async def _settled(engine: AsyncEngine, first: str, second: str, third: str) -> bool:
    by_id = {str(r["video_id"]): r for r in await rows(engine, videos)}
    return (
        by_id.get(first, {}).get("title") == "Cats"  # ready, and the upload read after it
        and by_id.get(second, {}).get("status") == "failed"
        and by_id.get(third, {}).get("status") == "ready"
        and by_id[third]["title"] == "Cats"
    )


async def test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine
):
    for topic in (f"{UPLOADS}.dlq", f"{PROCESSING}.dlq"):  # the topics themselves exist from the test before
        kafka_stack.create_topic(topic)
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    poison, fine = str(uuid7()), str(uuid7())
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    try:
        poisoned = uploaded(poison)
        # the author is not an id: the handler cannot make a command of it, however often it tries
        await broker.publish(
            UPLOADS,
            EventEnvelope.create(UPLOADED, "video_uploading", poison, {**poisoned.payload, "author_id": "nobody"}),
        )
        await broker.publish(UPLOADS, uploaded(fine))
        await until(lambda: _video(engine, fine))
        await until(lambda: kafka_stack.message_count(f"{UPLOADS}.dlq") == 1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    assert await _video(engine, poison) is None  # nothing of the poison got into the catalog
