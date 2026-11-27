import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from mytube_common.events import EventEnvelope
from mytube_common.kafka import KafkaEventConsumer, load_schemas
from mytube_common.outbox import OutboxPublisherConfig, publish_outbox_until
from mytube_common.testing.kafka import KafkaStack
from sqlalchemy.ext.asyncio import AsyncEngine

from auth.bootstrap import create_app
from auth.settings import Settings

pytestmark = pytest.mark.integration

TOPIC = "identity-events"
SCHEMAS = Path(__file__).parents[3] / "schemas" / TOPIC


async def test_after_sign_up_and_an_email_change_the_events_appear_in_identity_events(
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
        {"mytube.auth.UserRegistered": handle, "mytube.auth.UserEmailChanged": handle},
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

    with TestClient(create_app(Settings(database_url=database_url))) as client:
        password = "correct horse battery"
        created = client.post("/accounts", json={"email": "Ada@Example.com", "password": password})
        token = client.post("/login", json={"email": "ada@example.com", "password": password}).json()["access_token"]
        changed = client.post(
            "/account/email",
            json={"password": password, "new_email": "ada@lovelace.test"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert changed.status_code == 204  # noqa: PLR2004
        async with asyncio.timeout(60):
            while len(received) < 2:  # noqa: PLR2004
                await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(asyncio.gather(publisher, consuming), timeout=20)

    account_id = created.json()["id"]
    assert [(e.type, e.source, e.key) for e in received] == [
        ("mytube.auth.UserRegistered", "auth", account_id),
        ("mytube.auth.UserEmailChanged", "auth", account_id),  # the same key: the events of one user stay in order
    ]
    assert [e.payload for e in received] == [
        {"user_id": account_id, "email": ""},
        {"user_id": account_id, "email": ""},
    ]
