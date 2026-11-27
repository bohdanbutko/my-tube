import asyncio
import json
from collections.abc import Callable
from uuid import uuid7

import httpx
import pytest
from conftest import Mailpit
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventBroker
from mytube_common.testing.kafka import KafkaStack

from notification.consumer import run_consumer
from notification.settings import ConsumerSettings

pytestmark = pytest.mark.integration

UPLOADS, PROCESSING = "video-uploads", "video-processing"
RESETS = "password-resets"
UPLOADED = "mytube.video_uploading.VideoUploaded"
READY = "mytube.video_processing.VideoReady"
FAILED = "mytube.video_processing.VideoFailed"
RESET_REQUESTED = "mytube.auth.PasswordResetRequested"
TOPICS = {
    RESET_REQUESTED: RESETS,
    UPLOADED: UPLOADS,
    READY: PROCESSING,
    FAILED: PROCESSING,
}


def _schema(name: str, namespace: str, *fields: dict) -> str:
    return json.dumps({"type": "record", "name": name, "namespace": namespace, "fields": list(fields)})


def _string(name: str) -> dict:
    return {"name": name, "type": "string"}


# The schemas of the publishers as test fixtures: this service never imports the code of another one.
WRITER_SCHEMAS = {
    RESET_REQUESTED: _schema(
        "PasswordResetRequested",
        "mytube.auth",
        _string("user_id"),
        {"name": "email", "type": "string", "default": ""},  # not filled any more
        _string("reset_link"),
    ),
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


def reset_requested(user_id: str, link: str) -> EventEnvelope:
    payload = {"user_id": user_id, "email": "", "reset_link": link}
    return EventEnvelope.create(RESET_REQUESTED, "auth", user_id, payload)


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


class FakeAuth:
    """`auth` as a service sees it (0045): a token for the secret, an email for a token; the addresses can change."""

    def __init__(self, emails: dict[str, str]) -> None:
        self.emails = emails

    async def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/service-token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 900})
        email = self.emails.get(request.url.path.split("/")[2])
        return httpx.Response(200, json={"email": email}) if email else httpx.Response(404)

    def http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))


def settings_for(kafka_stack: KafkaStack, database_url: str, mailpit: Mailpit) -> ConsumerSettings:
    return ConsumerSettings(
        database_url=database_url,
        kafka_bootstrap_servers=kafka_stack.bootstrap_servers,
        schema_registry_url=kafka_stack.registry_url,
        smtp_host=mailpit.host,
        smtp_port=mailpit.smtp_port,
        auth_url="http://auth.test",
        auth_client_secret="its-secret",
    )


async def until(condition: Callable[[], object], timeout: float = 60) -> None:
    async with asyncio.timeout(timeout):
        while not await _truthy(condition()):
            await asyncio.sleep(0.1)


async def _truthy(value: object) -> bool:
    return bool(await value) if asyncio.iscoroutine(value) else bool(value)


async def test_the_authors_get_one_email_each_whichever_order_the_topics_deliver_and_however_many_times(
    kafka_stack: KafkaStack, database_url: str, mailpit: Mailpit
):
    for topic in (RESETS, UPLOADS, PROCESSING):
        kafka_stack.create_topic(topic)
    for event_type, schema in WRITER_SCHEMAS.items():
        kafka_stack.register_schema(f"{TOPICS[event_type]}-{event_type}", schema)
    early, late, unlucky = (str(uuid7()) for _ in range(3))
    auth = FakeAuth({early: "early@example.com", late: "late@example.com"})
    first, second, third, fourth = (str(uuid7()) for _ in range(4))
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings_for(kafka_stack, database_url, mailpit), stop, auth.http()))
    try:
        # the first video: the result comes before the upload
        await broker.publish(PROCESSING, ready(first))
        await broker.publish(UPLOADS, uploaded(first, late, "First"))
        # the second: the upload, the result twice, and the whole upload again
        await broker.publish(UPLOADS, uploaded(second, early, "Second"))
        await broker.publish(PROCESSING, ready(second))
        await broker.publish(PROCESSING, ready(second))
        await broker.publish(UPLOADS, uploaded(second, early, "Second"))
        # the third: a failure for an author `auth` does not know
        await broker.publish(UPLOADS, uploaded(third, unlucky, "Third"))
        await broker.publish(PROCESSING, failed(third, "not_a_video"))
        # a failure for the early author, to see the words of the explanation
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
    assert len(mailpit.messages()) == 3  # nothing twice, and nothing for the author `auth` does not know
    fourth_mail = next(m for m in mailpit.messages() if "Fourth" in m["Subject"])
    assert "too long" in mailpit.text_of(fourth_mail).lower()


async def test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_and_the_next_one_is_handled(
    kafka_stack: KafkaStack, database_url: str, mailpit: Mailpit
):
    for topic in (f"{UPLOADS}.dlq", f"{PROCESSING}.dlq", f"{RESETS}.dlq"):
        kafka_stack.create_topic(topic)
    user, video = str(uuid7()), str(uuid7())
    auth = FakeAuth({user: "fine@example.com"})
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    consumer = asyncio.create_task(run_consumer(settings_for(kafka_stack, database_url, mailpit), stop, auth.http()))
    try:
        # the author is not an id: the handler cannot make anything of it, however often it tries
        await broker.publish(UPLOADS, uploaded(str(uuid7()), "nobody", "Poison"))
        await broker.publish(UPLOADS, uploaded(video, user, "Fine"))
        await broker.publish(PROCESSING, ready(video))
        await until(lambda: len(mailpit.messages()) == 1)
        await until(lambda: kafka_stack.message_count(f"{UPLOADS}.dlq") == 1)
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    assert [m["Subject"] for m in mailpit.messages()] == ['Your video "Fine" is ready']


async def test_a_reset_link_goes_to_the_address_auth_has_and_only_once(
    kafka_stack: KafkaStack, database_url: str, mailpit: Mailpit
):
    kafka_stack.register_schema(f"{RESETS}-{RESET_REQUESTED}", WRITER_SCHEMAS[RESET_REQUESTED])
    user = str(uuid7())
    link = "http://localhost:5173/reset-password?token=the-secret"
    asked = reset_requested(user, link)
    broker = KafkaEventBroker(kafka_stack.bootstrap_servers, kafka_stack.registry_url, WRITER_SCHEMAS)
    stop = asyncio.Event()
    consumer = asyncio.create_task(
        run_consumer(settings_for(kafka_stack, database_url, mailpit), stop, FakeAuth({user: "ada@example.com"}).http())
    )
    try:
        await broker.publish(RESETS, asked)
        await broker.publish(RESETS, asked)  # the same event delivered again
        await until(lambda: len(mailpit.messages()) >= 1)
        await asyncio.sleep(2)  # time for a second email, if there were a bug that sends one
    finally:
        await broker.close()
        stop.set()
        await asyncio.wait_for(consumer, timeout=30)

    [reset] = mailpit.messages()
    assert (reset["To"][0]["Address"], reset["Subject"]) == ("ada@example.com", "Set a new password for my-tube")
    assert link in mailpit.text_of(reset)
