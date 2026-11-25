import pytest
from opentelemetry.sdk.trace import TracerProvider

from mytube_common.events import EventEnvelope

TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


def make(**changes) -> EventEnvelope:
    return EventEnvelope.create("mytube.auth.UserRegistered", "auth", "user-1", {"user_id": "user-1"}, **changes)


def test_the_trace_context_travels_in_a_header_and_comes_back():
    event = make(traceparent=TRACEPARENT)

    assert event.to_headers()["traceparent"] == TRACEPARENT.encode()
    assert EventEnvelope.from_headers(event.to_headers(), event.key, event.payload).traceparent == TRACEPARENT


def test_an_event_made_outside_of_a_trace_has_no_header_and_none_is_read():
    event = make()

    assert "traceparent" not in event.to_headers()
    assert EventEnvelope.from_headers(event.to_headers(), event.key, event.payload).traceparent is None


def test_an_event_made_in_a_span_takes_the_trace_context_of_the_span():
    tracer = TracerProvider().get_tracer("test")

    with tracer.start_as_current_span("request") as span:
        event = make()

    context = span.get_span_context()
    assert event.traceparent is not None
    assert event.traceparent.startswith(f"00-{context.trace_id:032x}-{context.span_id:016x}-")  # then the flags


@pytest.mark.parametrize("value", ["", "garbage", "00-short-ids-01"])
def test_a_header_that_is_not_a_trace_context_is_read_as_none_not_as_an_error(value):
    headers = {**make().to_headers(), "traceparent": value.encode()}

    assert EventEnvelope.from_headers(headers, "user-1", {}).traceparent is None


def test_the_trace_context_is_not_part_of_what_makes_two_events_equal():
    event = make()

    assert event == EventEnvelope(
        event.id, event.type, event.source, event.time, event.key, event.payload, traceparent=TRACEPARENT
    )
