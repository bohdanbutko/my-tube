from datetime import UTC, datetime
from uuid import uuid7

import pytest

from video_catalog.domain.events import ProcessingFailed, ProcessingRestarted, UploadRegistered, VideoBecameReady
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.infrastructure.postgres.event_records import from_record, to_record

pytestmark = pytest.mark.integration

AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
EVENTS = [
    UploadRegistered(uuid7(), "A title", "A text", AT),
    VideoBecameReady(PlayerData("b", "m.m3u8", "p.jpg", 1.5, (Rendition("360p", 640, 360, 1, "p"),)), AT),
    ProcessingFailed("not_a_video", "no video stream", retryable=False),
    ProcessingFailed("not_a_video", "no video stream", retryable=False, at=AT),
    ProcessingRestarted(),
]


@pytest.mark.parametrize("event", EVENTS, ids=lambda event: type(event).__name__)
def test_an_event_is_read_back_as_it_was_written(event):
    assert from_record(*to_record(event)) == event


def test_an_event_is_written_in_its_latest_version():
    assert [version for _, version, _ in map(to_record, EVENTS)] == [1, 1, 3, 3, 1]


@pytest.mark.parametrize(
    ("data", "retryable"),
    [
        ({"reason": "not_a_video", "message": "m"}, False),
        ({"reason": "too_long", "message": "m"}, False),
        ({"reason": "source_missing", "message": "m"}, False),
        ({"reason": "transcoding_failed", "message": "m"}, True),
        ({"reason": "retries_exhausted", "message": "m"}, True),
    ],
    ids=["not-a-video", "too-long", "source-missing", "transcoding-failed", "retries-exhausted"],
)
def test_a_failure_stored_before_it_had_retryable_is_read_with_the_value_it_would_have_had(data, retryable):
    """Version 1 of the record has no `retryable`: the upcaster says it, by the rule of the day the field was added."""
    event = from_record("ProcessingFailed", 1, data)

    assert event == ProcessingFailed(data["reason"], "m", retryable)


def test_a_failure_stored_before_it_had_the_time_is_read_without_one():
    event = from_record("ProcessingFailed", 2, {"reason": "retries_exhausted", "message": "m", "retryable": True})

    assert event == ProcessingFailed("retries_exhausted", "m", retryable=True, at=None)


def test_a_version_this_code_does_not_know_is_refused_and_not_guessed():
    with pytest.raises(ValueError, match="version 4"):
        from_record("ProcessingFailed", 4, {"reason": "x", "message": "y", "retryable": True})
