"""The rules of `architecture/event-contracts.md` as tests: what the registry (FULL_TRANSITIVE, as in Compose) accepts
as the next version of a schema and what it refuses. CI registers the schemas of the branch after those of `main`, so a
change that is refused here fails the build of a pull request."""

import json
from uuid import uuid4

import pytest
from confluent_kafka.schema_registry.error import SchemaRegistryError

from mytube_common.testing.kafka import KafkaStack

pytestmark = pytest.mark.integration


def record(*fields: dict) -> str:
    return json.dumps({"type": "record", "name": "Thing", "namespace": "mytube.test", "fields": list(fields)})


ID = {"name": "id", "type": "string"}
NOTE = {"name": "note", "type": "string", "default": ""}
FIRST = record(ID, NOTE)


@pytest.mark.parametrize(
    ("change", "next_version"),
    [
        ("add a field with a default", record(ID, NOTE, {"name": "locale", "type": "string", "default": "en"})),
        ("remove a field with a default", record(ID)),
    ],
)
def test_a_change_that_old_and_new_readers_both_survive_is_accepted(kafka_stack: KafkaStack, change: str, next_version):
    subject = f"contracts-{uuid4().hex[:8]}-mytube.test.Thing"
    kafka_stack.register_schema(subject, FIRST)

    kafka_stack.register_schema(subject, next_version)  # raises when the registry refuses it


@pytest.mark.parametrize(
    ("change", "next_version"),
    [
        ("add a field without a default", record(ID, NOTE, {"name": "email", "type": "string"})),
        ("remove a field without a default", record(NOTE)),
        ("rename a field", record({"name": "identifier", "type": "string"}, NOTE)),
        ("change the type of a field", record({"name": "id", "type": "int"}, NOTE)),
    ],
    ids=["add-without-default", "remove-without-default", "rename", "change-type"],
)
def test_a_breaking_change_is_refused_and_means_a_new_event_type(kafka_stack: KafkaStack, change: str, next_version):
    subject = f"contracts-{uuid4().hex[:8]}-mytube.test.Thing"
    kafka_stack.register_schema(subject, FIRST)

    with pytest.raises(SchemaRegistryError) as refused:
        kafka_stack.register_schema(subject, next_version)

    assert refused.value.http_status_code == 409  # incompatible
