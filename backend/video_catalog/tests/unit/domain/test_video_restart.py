from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from video_catalog.domain.events import ProcessingRestarted
from video_catalog.domain.player_data import PlayerData
from video_catalog.domain.video import Video, VideoStatus

AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
PLAYER_DATA = PlayerData("processed-videos", "v/hls/master.m3u8", "v/preview.jpg", 12.5, ())


def uploaded() -> Video:
    return Video.new(uuid7()).register_upload(uuid7(), "A title", "A text", AT)


def test_a_video_that_failed_for_a_reason_that_can_be_helped_is_being_processed_again_and_forgets_the_failure():
    video = uploaded().mark_failed("retries_exhausted", "3 attempts failed")

    again = video.restart_processing()

    assert (again.status, again.failure_reason, again.failure_message, again.failure_retryable) == (
        VideoStatus.UPLOADED,
        None,
        None,
        None,
    )
    assert again.new_events[-1] == ProcessingRestarted()
    assert (again.author_id, again.title) == (video.author_id, video.title)  # nothing else changes


def test_a_restarted_video_can_fail_again_or_become_ready():
    restarted = uploaded().mark_failed("transcoding_failed", "ffmpeg failed").restart_processing()

    assert restarted.mark_failed("transcoding_failed", "ffmpeg failed").status == VideoStatus.FAILED  # the same again
    assert restarted.mark_ready(PLAYER_DATA, AT).status == VideoStatus.READY


@pytest.mark.parametrize("state", ["permanent-failure", "uploaded", "ready"])
def test_a_video_that_did_not_fail_or_cannot_be_helped_is_left_as_it_is(state: str):
    video = {
        "permanent-failure": uploaded().mark_failed("not_a_video", "no video stream"),
        "uploaded": uploaded(),
        "ready": uploaded().mark_ready(PLAYER_DATA, AT),
    }[state]

    assert video.restart_processing() is video  # no event: the same video, nothing to store


def test_asking_twice_restarts_once():
    once = uploaded().mark_failed("retries_exhausted", "3 attempts failed").restart_processing()

    assert once.restart_processing() is once


def test_a_request_to_process_again_that_was_made_before_the_failure_that_is_known_is_not_acted_on():
    """The request and the failure are on two topics: the failure of the second try may be read before the request
    that started it, and then the video must stay failed, not wait for a try that is over."""
    failed = uploaded().mark_failed("retries_exhausted", "3 attempts failed", at=AT + timedelta(minutes=5))

    assert failed.restart_processing(requested_at=AT + timedelta(minutes=1)) is failed


def test_a_request_made_after_the_failure_restarts_it():
    failed = uploaded().mark_failed("retries_exhausted", "3 attempts failed", at=AT)

    assert failed.restart_processing(requested_at=AT + timedelta(minutes=1)).status == VideoStatus.UPLOADED


def test_a_failure_that_is_the_same_as_the_last_but_later_is_a_new_failure_and_the_same_event_again_is_not():
    first = uploaded().mark_failed("retries_exhausted", "3 attempts failed", at=AT)
    later = AT + timedelta(minutes=5)

    again = first.mark_failed("retries_exhausted", "3 attempts failed", at=later)

    assert again.failed_at == later  # so that a request made between the two tries is seen as stale
    assert again.mark_failed("retries_exhausted", "3 attempts failed", at=later) is again
    assert first.mark_failed("retries_exhausted", "3 attempts failed", at=AT) is first
    assert again.restart_processing(requested_at=AT + timedelta(minutes=1)) is again
