import json
from pathlib import Path
from uuid import UUID

import pytest
from fastavro import parse_schema, validate
from mytube_common.kafka import load_schemas

from auth.adapters.outbound.postgres.events import to_message
from auth.domain.email import Email
from auth.domain.events import UserEmailChanged, UserRegistered

SCHEMAS = Path(__file__).parents[2] / "schemas" / "identity-events"


@pytest.mark.parametrize(
    "event",
    [
        UserRegistered(user_id=UUID(int=1), email=Email("ada@example.com")),
        UserEmailChanged(user_id=UUID(int=1), email=Email("ada@lovelace.test")),
    ],
    ids=["user-registered", "user-email-changed"],
)
def test_the_message_of_an_event_matches_its_avro_schema_and_its_topic_folder(event):

    topic, envelope = to_message(event)

    schemas = load_schemas(SCHEMAS)
    assert topic == SCHEMAS.name
    assert envelope.type in schemas  # the type of the envelope is the full name of the record
    validate(envelope.payload, parse_schema(json.loads(schemas[envelope.type])), strict=True)
