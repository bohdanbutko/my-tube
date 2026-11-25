import asyncio
import json
from collections.abc import Callable
from uuid import uuid7

import pytest
from conftest import Mailpit
from db_helpers import rows
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack
from sqlalchemy.ext.asyncio import AsyncEngine

from notification.adapters.outbound.postgres.tables import emails
from notification.consumer import run_consumer
from notification.settings import ConsumerSettings

pytestmark = pytest.mark.integration

IDENTITY, UPLOADS, PROCESSING = "identity-events", "video-uploads", "video-processing"
REGISTERED = "mytube.auth.UserRegistered"
UPLOADED = "mytube.video_uploading.VideoUploaded"
READY = "mytube.video_processing.VideoReady"
FAILED = "mytube.video_processing.VideoFailed"
TOPICS = {REGISTERED: IDENTITY, UPLOADED: UPLOADS, READY: PROCESSING, FAILED: PROCESSING}


def _schema(name: str, namespace: str, *fields: dict) -> str:
    return json.dumps({"type": "record", "name": name, "namespace": namespace, "fields": list(fields)})


def _string(name: str) -> dict:
    return {"name": name, "type": "string"}


# The schemas of the publishers as test fixtures: this service never imports the code of another one.
WRITER_SCHEMAS = {
    REGISTERED: _schema("UserRegistered", "mytube.auth", _string("user_id"), _string("email")),
    UPLOADED: _schema(
        "VideoUploaded",
        "mytube.video_uploading",
        *map(_string, ("video_id", "author_id", "title", "description", "content_type", "bucket", "object_key")),
        {"name": "size", "type": "long"},
    ),
    READY: _schema(
        "VideoReady",
        "mytube.video_processing",
        *map(_string, ("video_id", "bucket", "master_playlist_key", "preview_key")),
        {"name": "duration_seconds", "type": "double"},
    ),
    FAILED: _schema("VideoFailed", "mytube.video_processing", *map(_string, ("video_id", "reason", "message"))),
}


def registered(user_id: str, email: str) -> EventEnvelope:
    return EventEnvelope.create(REGISTERED, "auth", user_id, {"user_id": user_id, "email": email})


def uploaded(video_id: str, author_id: str, title: str) -> EventEnvelope:
    payload = {
        "video_id": video_id,
        "author_id": author_id,
        "title": title,
        "description": "",
        "content_type": "video/mp4",
        "size": 1,
        "bucket": "raw-videos",
        "object_key": f"{video_id}/source",
    }
    return EventEnvelope.create(UPLOADED, "video_uploading", video_id, payload)


def ready(video_id: str) -> EventEnvelope:
    payload = {
        "video_id": video_id,
        "bucket": "processed-videos",
        "master_playlist_key": "m",
        "preview_key": "p",
        "duration_seconds": 1.0,
    }
    return EventEnvelope.create(READY, "video_processing", video_id, payload)


def failed(video_id: str, reason: str) -> EventEnvelope:
    payload = {"video_id": video_id, "reason": reason, "message": "words"}
    return EventEnvelope.create(FAILED, "video_processing", video_id, payload)


async def until(condition: Callable[[], object], timeout: float = 60) -> None:
    async with asyncio.timeout(timeout):
        while not await _truthy(condition()):
            await asyncio.sleep(0.1)


async def _truthy(value: object) -> bool:
    return bool(await value) if asyncio.iscoroutine(value) else bool(value)


async def test_the_authors_get_one_email_each_whichever_order_the_three_topics_deliver_and_however_many_times(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine, mailpit: Mailpit
):
    for topic in (IDENTITY, UPLOADS, PROCESSING):
        kafka_stack.create_topic(topic)
    for event_type, schema in WRITER_SCHEMAS.items():
        kafka_stack.register_schema(f"{TOPICS[event_type]}-{event_type}", schema)
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
        smtp_host=mailpit.host,
        smtp_port=mailpit.smtp_port,
    )
    early, late, unlucky = (str(uuid7()) for _ in range(3))
    first, second, third = (str(uuid7()) for _ in range(3))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    # The author who registered before the service existed: the directory is filled by reading the topic from its start.
    await broker.publish(IDENTITY, registered(early, "early@example.com"))
    consumer = asyncio.create_task(run_consumer(settings, stop))
    try:
        await until(lambda: _directory_is(engine, {early: "early@example.com"}))
        # the first video: the result comes before the upload and before the address of a late author
        await broker.publish(PROCESSING, ready(first))
        await broker.publish(UPLOADS, uploaded(first, late, "First"))
        await broker.publish(IDENTITY, registered(late, "late@example.com"))
        # the second: the upload, the result twice, and the whole upload again
        await broker.publish(UPLOADS, uploaded(second, early, "Second"))
        await broker.publish(PROCESSING, ready(second))
        await broker.publish(PROCESSING, ready(second))
        await broker.publish(UPLOADS, uploaded(second, early, "Second"))
        # the third: a failure for an author whose address is never learned
        await broker.publish(UPLOADS, uploaded(third, unlucky, "Third"))
        await broker.publish(PROCESSING, failed(third, "not_a_video"))
        # a failure for the early author, to see the words of the explanation
        fourth = str(uuid7())
        await broker.publish(UPLOADS, uploaded(fourth, early, "Fourth"))
        await broker.publish(PROCESSING, failed(fourth, "too_long"))
        await until(lambda: len(mailpit.messages()) >= 3)
        await asyncio.sleep(2)  # time for a second email, if there were a bug that sends one
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    sent = {(m["To"][0]["Address"], m["Subject"]) for m in mailpit.messages()}
    assert sent == {
        ("late@example.com", 'Your video "First" is ready'),
        ("early@example.com", 'Your video "Second" is ready'),
        ("early@example.com", 'Your video "Fourth" could not be processed'),
    }
    assert len(mailpit.messages()) == 3  # nothing twice, and nothing for the author with no address
    fourth_mail = next(m for m in mailpit.messages() if "Fourth" in m["Subject"])
    assert "too long" in mailpit.text_of(fourth_mail).lower()


async def _directory_is(engine: AsyncEngine, expected: dict[str, str]) -> bool:
    return {str(row["user_id"]): row["email"] for row in await rows(engine, emails)} == expected


async def test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, database_url: str, engine: AsyncEngine, mailpit: Mailpit
):
    for topic in (f"{UPLOADS}.dlq", f"{PROCESSING}.dlq", f"{IDENTITY}.dlq"):  # the topics themselves exist from before
        kafka_stack.create_topic(topic)
    settings = ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
        smtp_host=mailpit.host,
        smtp_port=mailpit.smtp_port,
    )
    user, video = str(uuid7()), str(uuid7())
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings, stop))
    try:
        # the author is not an id: the handler cannot make anything of it, however often it tries
        await broker.publish(UPLOADS, uploaded(str(uuid7()), "nobody", "Poison"))
        await broker.publish(IDENTITY, registered(user, "fine@example.com"))
        await broker.publish(UPLOADS, uploaded(video, user, "Fine"))
        await broker.publish(PROCESSING, ready(video))
        await until(lambda: len(mailpit.messages()) == 1)
        await until(lambda: kafka_stack.message_count(f"{UPLOADS}.dlq") == 1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    assert [m["Subject"] for m in mailpit.messages()] == ['Your video "Fine" is ready']
