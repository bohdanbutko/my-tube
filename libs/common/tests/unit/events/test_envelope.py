from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest

from mytube_common.events import EventEnvelope, InvalidEnvelope

NOW = datetime(2026, 10, 14, 17, 26, 18, 642378, tzinfo=UTC)
ID = UUID("01a13b73-5d0d-7096-807d-23a80935003e")


def make(**changes: Any) -> EventEnvelope:
    base = EventEnvelope(ID, "UserRegistered", "auth", NOW, "user-1", {"user_id": "user-1", "email": "a@example.com"})
    return replace(base, **changes)


def headers_of(envelope: EventEnvelope) -> dict[str, bytes]:
    return envelope.to_headers()


# --- creating an envelope


def test_create_fills_in_a_version_7_id_and_the_current_utc_time():
    before = datetime.now(UTC)

    envelope = EventEnvelope.create(type="UserRegistered", source="auth", key="user-1", payload={})

    assert envelope.id.version == 7
    assert before <= envelope.time <= datetime.now(UTC)
    assert envelope.time.utcoffset() == timedelta(0)


def test_ids_created_one_after_another_are_ordered():
    first = EventEnvelope.create(type="T", source="s", key="k", payload={})
    second = EventEnvelope.create(type="T", source="s", key="k", payload={})

    assert first.id != second.id
    assert first.id < second.id


def test_create_takes_an_explicit_id_and_time():
    envelope = EventEnvelope.create(type="T", source="s", key="k", payload={}, id=ID, time=NOW)

    assert envelope.id == ID
    assert envelope.time == NOW


def test_an_empty_payload_is_allowed():
    assert make(payload={}).payload == {}


def test_an_envelope_cannot_be_changed():
    envelope = make()

    with pytest.raises(AttributeError):
        envelope.type = "Other"  # ty: ignore[invalid-assignment]


# --- invalid envelopes


@pytest.mark.parametrize("field", ["type", "source", "key"])
@pytest.mark.parametrize("value", ["", "   "])
def test_type_source_and_key_must_not_be_blank(field: str, value: str):
    with pytest.raises(InvalidEnvelope, match=field):
        make(**{field: value})


def test_the_time_must_know_its_time_zone():
    with pytest.raises(InvalidEnvelope, match="time"):
        make(time=datetime(2026, 10, 14, 17, 26, 18))


def test_the_time_must_be_in_utc():
    with pytest.raises(InvalidEnvelope, match="UTC"):
        make(time=datetime(2026, 10, 14, 19, 26, 18, tzinfo=timezone(timedelta(hours=2))))


# --- headers


def test_to_headers_writes_the_cloudevents_attributes_as_bytes():
    assert headers_of(make()) == {
        "ce_specversion": b"1.0",
        "ce_id": b"01a13b73-5d0d-7096-807d-23a80935003e",
        "ce_type": b"UserRegistered",
        "ce_source": b"auth",
        "ce_time": b"2026-10-14T17:26:18.642378Z",
    }


def test_the_key_and_the_payload_are_not_headers():
    headers = headers_of(make())

    assert not any("user-1" in value.decode() for value in headers.values())


def test_headers_and_the_message_give_the_envelope_back_unchanged():
    original = make()

    restored = EventEnvelope.from_headers(original.to_headers(), key=original.key, payload=original.payload)

    assert restored == original
    assert restored.time.microsecond == 642378


def test_a_time_without_microseconds_survives_the_round_trip():
    original = make(time=datetime(2026, 10, 14, 17, 26, 18, tzinfo=UTC))

    restored = EventEnvelope.from_headers(original.to_headers(), key=original.key, payload=original.payload)

    assert restored == original


# --- reading headers that came from Kafka


def test_kafka_headers_arrive_as_a_list_of_pairs_and_unknown_ones_are_ignored():
    pairs = [
        ("traceparent", b"00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"),
        *headers_of(make()).items(),
        ("x-anything", b"something"),
    ]

    restored = EventEnvelope.from_headers(pairs, key="user-1", payload={"user_id": "user-1"})

    assert restored.type == "UserRegistered"
    assert restored.source == "auth"


def test_text_header_values_are_accepted_too():
    headers = {name: value.decode() for name, value in headers_of(make()).items()}

    restored = EventEnvelope.from_headers(headers, key="user-1", payload=make().payload)

    assert restored == make()


def test_any_uuid_is_accepted_when_reading_but_only_version_7_is_created():
    foreign = make(id=uuid4())

    restored = EventEnvelope.from_headers(foreign.to_headers(), key=foreign.key, payload=foreign.payload)

    assert restored.id == foreign.id
    assert restored.id.version == 4


def test_a_time_with_another_offset_is_converted_to_utc_when_reading():
    headers = headers_of(make()) | {"ce_time": b"2026-10-14T19:26:18.642378+02:00"}

    restored = EventEnvelope.from_headers(headers, key="user-1", payload={})

    assert restored.time == NOW
    assert restored.time.utcoffset() == timedelta(0)


@pytest.mark.parametrize("name", ["ce_id", "ce_type", "ce_source", "ce_time"])
def test_a_missing_required_header_is_named_in_the_error(name: str):
    headers = headers_of(make())
    del headers[name]

    with pytest.raises(InvalidEnvelope, match=name):
        EventEnvelope.from_headers(headers, key="user-1", payload={})


def test_a_header_that_is_not_a_valid_uuid_is_rejected():
    headers = headers_of(make()) | {"ce_id": b"not-a-uuid"}

    with pytest.raises(InvalidEnvelope, match="ce_id"):
        EventEnvelope.from_headers(headers, key="user-1", payload={})


@pytest.mark.parametrize("value", [b"yesterday", b"2026-10-14T17:26:18"])
def test_a_time_header_that_is_unreadable_or_has_no_zone_is_rejected(value: bytes):
    headers = headers_of(make()) | {"ce_time": value}

    with pytest.raises(InvalidEnvelope, match="ce_time"):
        EventEnvelope.from_headers(headers, key="user-1", payload={})


def test_a_blank_key_is_rejected_when_reading_too():
    with pytest.raises(InvalidEnvelope, match="key"):
        EventEnvelope.from_headers(headers_of(make()), key="", payload={})
