import asyncio
import contextlib
import json
from collections.abc import Callable
from uuid import UUID, uuid7

import pytest
from confluent_kafka import KafkaException
from db_helpers import rows
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack
from rabbit import drain
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

from video_processing.adapters.outbound.postgres.tables import processing_jobs
from video_processing.consumer import run_consumer
from video_processing.settings import ConsumerSettings

pytestmark = pytest.mark.integration

TOPIC = "video-uploads"
TYPE = "mytube.video_uploading.VideoUploaded"
# The schema of the publisher (video_uploading) as a test fixture: this service never imports the code of another one.
WRITER_SCHEMA = json.dumps(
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
)


def uploaded(video_id: str) -> EventEnvelope:
    return EventEnvelope.create(
        TYPE,
        "video_uploading",
        video_id,
        {
            "video_id": video_id,
            "author_id": str(uuid7()),
            "title": "Cats",
            "description": "",
            "content_type": "video/mp4",
            "size": 40 * 1024 * 1024 * 1024,
            "bucket": "raw-videos",
            "object_key": f"{video_id}/source",
        },
    )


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


async def test_an_uploaded_video_gets_one_job_in_the_queue_however_many_times_the_event_arrives(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine, rabbitmq_url: str
):
    ensure_topics(kafka_stack, TOPIC)
    kafka_stack.register_schema(f"{TOPIC}-{TYPE}", WRITER_SCHEMA)
    settings = ConsumerSettings(
        database_url=database_url,
        rabbitmq_url=rabbitmq_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    video_id = str(uuid7())
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, {TYPE: WRITER_SCHEMA})
    try:
        await broker.publish(TOPIC, uploaded(video_id))
        await broker.publish(TOPIC, uploaded(video_id))  # delivered twice: the same video
        other = str(uuid7())
        await broker.publish(TOPIC, uploaded(other))  # a marker: when its job exists, the two above are handled
        await until(lambda: _row_of(engine, other))
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    jobs = {str(row["video_id"]): row for row in await rows(engine, processing_jobs)}
    assert set(jobs) == {video_id, other}  # one job per video
    job = jobs[video_id]
    assert (job["bucket"], job["object_key"], job["content_type"], job["size"], job["status"]) == (
        "raw-videos",
        f"{video_id}/source",
        "video/mp4",
        40 * 1024 * 1024 * 1024,
        "queued",
    )
    assert job["enqueued_at"] is not None
    messages = [json.loads(message.body)["video_id"] for message in await drain(rabbitmq_url)]
    assert sorted(messages) == sorted([video_id, other])  # one message per video, not one per event


async def _row_of(engine: AsyncEngine, video_id: str) -> bool:
    # its job is saved and the queue took it: the two events of the other video came before, so they are handled
    return any(str(r["video_id"]) == video_id and r["enqueued_at"] for r in await rows(engine, processing_jobs))


async def test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine, rabbitmq_url: str
):
    ensure_topics(kafka_stack, TOPIC, f"{TOPIC}.dlq")
    kafka_stack.register_schema(f"{TOPIC}-{TYPE}", WRITER_SCHEMA)
    settings = ConsumerSettings(
        database_url=database_url,
        rabbitmq_url=rabbitmq_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    fine = str(uuid7())
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, {TYPE: WRITER_SCHEMA})
    try:
        await broker.publish(TOPIC, uploaded("not an id"))  # nothing a handler can make of it, however often it tries
        await broker.publish(TOPIC, uploaded(fine))
        await until(lambda: _row_of(engine, fine))
        await until(lambda: kafka_stack.message_count(f"{TOPIC}.dlq") == 1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    assert [json.loads(message.body)["video_id"] for message in await drain(rabbitmq_url)] == [fine]


RETRY_TYPE = "mytube.video_uploading.ProcessingRetryRequested"
RETRY_WRITER_SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "ProcessingRetryRequested",
        "namespace": "mytube.video_uploading",
        "fields": [{"name": "video_id", "type": "string"}],
    }
)


async def test_a_retry_request_puts_a_failed_job_that_can_be_helped_back_in_the_queue_and_leaves_the_others(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine, rabbitmq_url: str
):
    ensure_topics(kafka_stack, TOPIC)
    kafka_stack.register_schema(f"{TOPIC}-{TYPE}", WRITER_SCHEMA)
    kafka_stack.register_schema(f"{TOPIC}-{RETRY_TYPE}", RETRY_WRITER_SCHEMA)
    settings = ConsumerSettings(
        database_url=database_url,
        rabbitmq_url=rabbitmq_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
    )
    helped, hopeless = str(uuid7()), str(uuid7())
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    broker = KafkaEventBroker(
        kafka_stack.bootstrap_servers, kafka_stack.registry_url, {TYPE: WRITER_SCHEMA, RETRY_TYPE: RETRY_WRITER_SCHEMA}
    )

    def retry_of(video_id: str) -> EventEnvelope:
        return EventEnvelope.create(RETRY_TYPE, "video_uploading", video_id, {"video_id": video_id})

    try:
        for video_id in (helped, hopeless):
            await broker.publish(TOPIC, uploaded(video_id))
        await until(lambda: _rows_of(engine, helped, hopeless))
        await drain(rabbitmq_url)  # the messages of the first time
        async with engine.begin() as connection:  # the jobs failed: one that retrying could help, one that could not
            for video_id, reason in ((helped, "retries_exhausted"), (hopeless, "not_a_video")):
                await connection.execute(
                    update(processing_jobs)
                    .where(processing_jobs.c.video_id == UUID(video_id))
                    .values(status="failed", failure_reason=reason, attempts=3)
                )
        for video_id in (helped, hopeless):
            await broker.publish(TOPIC, retry_of(video_id))
        await until(lambda: _is_queued_again(engine, helped))
        await asyncio.sleep(1)  # the other request was handled before the one above, or is left alone for good
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    jobs = {str(row["video_id"]): row for row in await rows(engine, processing_jobs)}
    assert (jobs[helped]["status"], jobs[helped]["attempts"], jobs[helped]["failure_reason"]) == ("queued", 0, None)
    assert (jobs[hopeless]["status"], jobs[hopeless]["failure_reason"]) == ("failed", "not_a_video")
    assert [json.loads(message.body)["video_id"] for message in await drain(rabbitmq_url)] == [helped]


async def _rows_of(engine: AsyncEngine, *video_ids: str) -> bool:
    return all([await _row_of(engine, video_id) for video_id in video_ids])


async def _is_queued_again(engine: AsyncEngine, video_id: str) -> bool:
    return any(
        str(r["video_id"]) == video_id and r["status"] == "queued" and r["attempts"] == 0 and r["enqueued_at"]
        for r in await rows(engine, processing_jobs)
    )
