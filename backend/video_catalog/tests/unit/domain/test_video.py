from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from video_catalog.domain.errors import InvalidTransition
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video, VideoStatus

READY_AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = uuid7()
UPLOADED_AT = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)
PLAYER_DATA = PlayerData(
    bucket="processed-videos",
    master_playlist_key="v/hls/master.m3u8",
    preview_key="v/preview.jpg",
    duration_seconds=12.5,
    renditions=(Rendition("720p", 1280, 720, 2_828_000, "v/hls/720p/index.m3u8"),),
)


def new_video() -> Video:
    return Video.new(uuid7())


def uploaded(video: Video) -> Video:
    return video.register_upload(AUTHOR, "A title", "A description", UPLOADED_AT)


def ready(video: Video) -> Video:
    return video.mark_ready(PLAYER_DATA, READY_AT)


def failed(video: Video) -> Video:
    return video.mark_failed("not_a_video", "the file has no video stream")


def test_a_video_nobody_has_described_is_uploaded_and_knows_nothing_else():
    video = new_video()

    assert video.status == VideoStatus.UPLOADED
    assert (video.author_id, video.title, video.description, video.player_data, video.ready_at) == (None,) * 5


def test_the_upload_gives_the_author_and_the_text_and_leaves_the_status():
    video = uploaded(new_video())

    assert (video.author_id, video.title, video.description) == (AUTHOR, "A title", "A description")
    assert video.uploaded_at == UPLOADED_AT
    assert video.status == VideoStatus.UPLOADED


def test_a_second_upload_of_the_same_video_changes_nothing():
    video = uploaded(new_video())

    assert video.register_upload(uuid7(), "Another title", "Another text", UPLOADED_AT + timedelta(hours=1)) == video


def test_a_video_that_is_ready_has_its_player_data_and_the_time_it_became_ready():
    video = ready(new_video())

    assert (video.status, video.player_data, video.ready_at) == (VideoStatus.READY, PLAYER_DATA, READY_AT)


def test_a_repeated_ready_takes_the_new_player_data_and_keeps_the_first_time():
    """The time orders the feed: a replay of an event must not move the video."""
    newer = PlayerData("processed-videos", "v/hls/master.m3u8", "v/preview.jpg", 12.5, ())

    video = ready(new_video()).mark_ready(newer, READY_AT + timedelta(days=1))

    assert (video.player_data, video.ready_at) == (newer, READY_AT)


def test_a_video_that_failed_has_the_reason_and_the_message():
    video = failed(new_video())

    assert (video.status, video.failure_reason, video.failure_message) == (
        VideoStatus.FAILED,
        "not_a_video",
        "the file has no video stream",
    )


def test_a_video_that_failed_can_become_ready_after_it_is_processed_again_and_forgets_the_failure():
    video = ready(failed(new_video()))

    assert (video.status, video.failure_reason, video.failure_message) == (VideoStatus.READY, None, None)


def test_a_video_that_is_ready_cannot_fail():
    with pytest.raises(InvalidTransition):
        failed(ready(new_video()))


def test_the_events_give_the_same_video_in_any_order():
    """VideoUploaded and VideoReady come from different topics, so either may be read first."""
    video = new_video()

    upload_first = ready(uploaded(video))
    ready_first = uploaded(ready(video))

    assert upload_first == ready_first
    assert upload_first.status == VideoStatus.READY


@pytest.mark.parametrize("event", [uploaded, ready, failed], ids=["uploaded", "ready", "failed"])
def test_an_event_that_comes_twice_does_what_it_does_once(event):
    once = event(new_video())

    assert event(once) == once
