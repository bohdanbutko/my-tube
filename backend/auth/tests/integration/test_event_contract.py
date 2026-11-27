import json
from pathlib import Path
from uuid import UUID

import pytest
from fastavro import parse_schema, validate
from mytube_common.kafka import load_schemas

from auth.adapters.outbound.postgres.events import to_message
from auth.domain.email import Email
from auth.domain.events import PasswordResetRequested, UserEmailChanged, UserRegistered

SCHEMAS = Path(__file__).parents[2] / "schemas"
ADA = Email("ada@example.com")


@pytest.mark.parametrize(
    ("event", "topic"),
    [
        (UserRegistered(user_id=UUID(int=1)), "identity-events"),
        (UserEmailChanged(user_id=UUID(int=1)), "identity-events"),
        (PasswordResetRequested(UUID(int=1), "http://x/reset?token=t"), "password-resets"),
    ],
    ids=["user-registered", "user-email-changed", "password-reset-requested"],
)
def test_the_message_of_an_event_matches_its_avro_schema_and_its_topic_folder(event, topic: str):
    published_topic, envelope = to_message(event)

    schemas = load_schemas(SCHEMAS / topic)  # schemas/<topic>/<Record>.avsc: the folder is the topic
    assert published_topic == topic
    assert envelope.type in schemas  # the type of the envelope is the full name of the record
    validate(envelope.payload, parse_schema(json.loads(schemas[envelope.type])), strict=True)


@pytest.mark.parametrize(
    "event",
    [UserRegistered(UUID(int=1)), UserEmailChanged(UUID(int=1)), PasswordResetRequested(UUID(int=1), "http://x")],
    ids=["user-registered", "user-email-changed", "password-reset-requested"],
)
def test_no_event_carries_an_address(event):
    _, envelope = to_message(event)

    assert envelope.payload["email"] == ""  # the field stays in the schemas, with a default, and is never filled (0045)
