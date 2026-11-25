"""The aggregate in the form given / when / then: given the events that happened, when a command comes, then these
events are recorded (or the command is refused). No database, no doubles."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from video_catalog.domain.errors import InvalidTransition
from video_catalog.domain.events import ProcessingFailed, UploadRegistered, VideoBecameReady, VideoEvent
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
        ("source_missing", False),
        ("a_reason_nobody_knows_yet", True),
    ],
)
def test_a_failure_says_whether_processing_the_video_again_could_help(reason, retryable):
    """When the file itself is the problem (not a video, too long, gone) another try gives the same."""
    video = Video.new(uuid7()).mark_failed(reason, "a message")

    assert video.failure_retryable is retryable
    assert video.new_events == (ProcessingFailed(reason, "a message", retryable),)
