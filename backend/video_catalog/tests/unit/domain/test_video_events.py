"""The aggregate in the form given / when / then: given the events that happened, when a command comes, then these
events are recorded (or the command is refused). No database, no doubles."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from video_catalog.domain.errors import InvalidDetails, InvalidTransition, NotTheAuthor, UnknownVideo
from video_catalog.domain.events import (
    DetailsChanged,
    ProcessingFailed,
    UploadRegistered,
    VideoBecameReady,
    VideoEvent,
)
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video, VideoStatus

AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = uuid7()
DATA = PlayerData(
    "processed-videos", "v/hls/master.m3u8", "v/preview.jpg", 12.5, (Rendition("720p", 1280, 720, 1, "p"),)
)
OTHER_DATA = PlayerData("processed-videos", "v/hls/master.m3u8", "v/preview.jpg", 99.0, ())

UPLOADED = UploadRegistered(AUTHOR, "A title", "A text", AT)
READY = VideoBecameReady(DATA, AT)
FAILED = ProcessingFailed("not_a_video", "no video stream", retryable=False)

Command = Callable[[Video], Video]


def upload(video: Video) -> Video:
    return video.register_upload(AUTHOR, "Another title", "Another text", AT + timedelta(hours=1))


def ready(data: PlayerData, at: datetime = AT) -> Command:
    return lambda video: video.mark_ready(data, at)


def fail(video: Video) -> Video:
    return video.mark_failed("not_a_video", "no video stream")


def when(given: list[VideoEvent], command: Command) -> Video:
    return command(Video.replay(uuid7(), given))


@pytest.mark.parametrize(
    ("given", "command", "then"),
    [
        ([], lambda v: v.register_upload(AUTHOR, "A title", "A text", AT), [UPLOADED]),
        ([], ready(DATA), [READY]),
        ([], fail, [FAILED]),
        ([UPLOADED], upload, []),
        ([READY], ready(DATA, AT + timedelta(days=1)), []),
        ([READY], ready(OTHER_DATA, AT + timedelta(days=1)), [VideoBecameReady(OTHER_DATA, AT + timedelta(days=1))]),
        ([FAILED], fail, []),
        ([FAILED], ready(DATA), [READY]),
        (
            [FAILED],
            lambda v: v.mark_failed("too_long", "an hour"),
            [ProcessingFailed("too_long", "an hour", retryable=False)],
        ),
        ([UPLOADED], ready(DATA), [READY]),
        (
            [READY],
            lambda v: v.register_upload(AUTHOR, "A title", "A text", AT),
            [UploadRegistered(AUTHOR, "A title", "A text", AT)],
        ),
    ],
    ids=[
        "an-upload-is-recorded",
        "a-ready-video-nobody-described-is-recorded",
        "a-failure-is-recorded",
        "a-second-upload-records-nothing",
        "the-same-ready-again-records-nothing",
        "other-player-data-is-recorded",
        "the-same-failure-again-records-nothing",
        "a-failed-video-processed-again-becomes-ready",
        "a-different-failure-is-recorded",
        "an-upload-then-ready",
        "ready-before-the-upload-event-is-read",
    ],
)
def test_a_command_records_the_events_it_decides_and_none_when_nothing_changes(given, command, then):
    assert when(given, command).new_events == tuple(then)


def test_a_command_that_the_state_forbids_is_refused_and_records_nothing():
    with pytest.raises(InvalidTransition):
        when([READY], fail)


def test_the_state_is_the_events_replayed_and_a_loaded_video_has_nothing_new_to_store():
    video = Video.replay(uuid7(), [UPLOADED, READY])

    assert (video.status, video.title, video.player_data, video.uploaded_at, video.ready_at) == (
        VideoStatus.READY,
        "A title",
        DATA,
        AT,
        AT,
    )
    assert (video.version, video.new_events) == (2, ())


def test_each_event_counts_in_the_version_and_the_first_time_of_ready_stays():
    video = Video.replay(uuid7(), [READY, VideoBecameReady(OTHER_DATA, AT + timedelta(days=1))])

    assert (video.version, video.ready_at, video.player_data) == (2, AT, OTHER_DATA)


@pytest.mark.parametrize(
    ("reason", "retryable"),
    [
        ("transcoding_failed", True),
        ("retries_exhausted", True),
        ("not_a_video", False),
        ("too_long", False),
        ("too_large", False),
        ("source_missing", False),
        ("a_reason_nobody_knows_yet", False),  # the same rule as `video_processing`: only what is known to help
    ],
)
def test_a_failure_says_whether_processing_the_video_again_could_help(reason, retryable):
    """Only a failure that is not the fault of the file (the transcoding, the attempts) may be tried again: a reason
    that nobody has classified yet is not offered, as `video_processing` would not do it."""
    video = Video.new(uuid7()).mark_failed(reason, "a message")

    assert video.failure_retryable is retryable
    assert video.new_events == (ProcessingFailed(reason, "a message", retryable),)


def change(video: Video) -> Video:
    return video.change_details(AUTHOR, "  A better title  ", "A better text")


CHANGED = DetailsChanged("A better title", "A better text")


@pytest.mark.parametrize(
    ("given", "command", "then"),
    [
        ([UPLOADED], change, [CHANGED]),
        ([UPLOADED, READY], change, [CHANGED]),
        ([UPLOADED, FAILED], change, [CHANGED]),
        ([UPLOADED, CHANGED], change, []),
        ([UPLOADED], lambda v: v.change_details(AUTHOR, "A title", "A text"), []),
        ([UPLOADED], lambda v: v.change_details(AUTHOR, "  A title ", "A text"), []),
        ([UPLOADED], lambda v: v.change_details(AUTHOR, "A title", ""), [DetailsChanged("A title", "")]),
    ],
    ids=[
        "the-author-changes-the-text",
        "of-a-ready-video-too",
        "of-a-failed-video-too",
        "the-same-change-again-records-nothing",
        "no-change-records-nothing",
        "spaces-around-the-title-are-not-a-change",
        "an-empty-description-is-allowed",
    ],
)
def test_the_author_changes_the_title_and_the_description_and_a_change_that_changes_nothing_is_no_event(
    given, command, then
):
    assert when(given, command).new_events == tuple(then)


def test_the_change_is_in_the_state_and_the_status_stays():
    video = when([UPLOADED, READY], change)

    assert (video.title, video.description, video.status) == ("A better title", "A better text", VideoStatus.READY)


def test_somebody_else_cannot_change_the_text():
    with pytest.raises(NotTheAuthor):
        when([UPLOADED], lambda v: v.change_details(uuid7(), "Hijacked", "Hijacked"))


def test_a_video_whose_upload_has_not_been_read_is_unknown_to_everybody_even_to_its_author():
    with pytest.raises(UnknownVideo):
        when([READY], change)  # ready, but no author yet
    with pytest.raises(UnknownVideo):
        when([], change)


@pytest.mark.parametrize(
    ("title", "description", "field"),
    [("", "", "title"), ("   ", "", "title"), ("x" * 101, "", "title"), ("A title", "x" * 5001, "description")],
    ids=["empty-title", "blank-title", "long-title", "long-description"],
)
def test_a_title_has_1_to_100_characters_and_a_description_at_most_5000(title, description, field):
    with pytest.raises(InvalidDetails) as refused:
        when([UPLOADED], lambda v: v.change_details(AUTHOR, title, description))

    assert refused.value.field == field


CONTROL_CHARACTERS = ["two\nlines", "carriage\rreturn", "a\ttab", "nul\x00byte"]


@pytest.mark.parametrize("title", CONTROL_CHARACTERS, ids=["lf", "cr", "tab", "nul"])
def test_a_title_cannot_have_a_line_break_or_another_control_character(title):
    with pytest.raises(InvalidDetails) as refused:
        when([UPLOADED], lambda v: v.change_details(AUTHOR, title, "A text"))

    assert refused.value.field == "title"


def test_a_description_may_have_line_breaks():
    video = when([UPLOADED], lambda v: v.change_details(AUTHOR, "A title", "one\ntwo"))

    assert video.description == "one\ntwo"


def test_the_longest_title_and_description_are_allowed():
    video = when([UPLOADED], lambda v: v.change_details(AUTHOR, "x" * 100, "y" * 5000))

    assert (len(video.title or ""), len(video.description or "")) == (100, 5000)
