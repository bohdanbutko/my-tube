import itertools
import logging
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid7

import pytest
from in_memory import InMemoryDatabase, InMemoryUnitOfWork, InMemoryVideos

from video_catalog.application.commands.change_video_details import ChangeVideoDetails, ChangeVideoDetailsHandler
from video_catalog.application.commands.mark_video_failed import MarkVideoFailed, MarkVideoFailedHandler
from video_catalog.application.commands.mark_video_ready import MarkVideoReady, MarkVideoReadyHandler
from video_catalog.application.commands.register_uploaded_video import (
    RegisterUploadedVideo,
    RegisterUploadedVideoHandler,
)
from video_catalog.application.commands.restart_processing import RestartProcessing, RestartProcessingHandler
from video_catalog.domain.errors import ConcurrentChange, NotTheAuthor, UnknownVideo
from video_catalog.domain.player_data import PlayerData
from video_catalog.domain.video import VideoStatus

AUTHOR = uuid7()
UPLOADED_AT = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)
READY_AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
PLAYER_DATA = PlayerData("processed-videos", "v/hls/master.m3u8", "v/preview.jpg", 12.5, ())


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def handlers(database):
    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    return (
        RegisterUploadedVideoHandler(unit_of_work),
        MarkVideoReadyHandler(unit_of_work),
        MarkVideoFailedHandler(unit_of_work),
    )


async def test_the_first_event_of_a_video_creates_it_whichever_it_is(database, handlers):
    register, ready, failed = handlers
    uploaded_id, ready_id, failed_id = uuid7(), uuid7(), uuid7()

    await register(RegisterUploadedVideo(uploaded_id, AUTHOR, "A title", "A text", UPLOADED_AT))
    await ready(MarkVideoReady(ready_id, PLAYER_DATA, ready_at=READY_AT))
    await failed(MarkVideoFailed(failed_id, "not_a_video", "no video stream"))

    assert [database.videos[i].status for i in (uploaded_id, ready_id, failed_id)] == [
        VideoStatus.UPLOADED,
        VideoStatus.READY,
        VideoStatus.FAILED,
    ]
    assert database.videos[uploaded_id].title == "A title"
    assert database.videos[uploaded_id].uploaded_at == UPLOADED_AT


async def test_the_events_of_one_video_build_on_each_other_whichever_comes_first(database, handlers):
    register, ready, _ = handlers
    first, second = uuid7(), uuid7()

    await register(RegisterUploadedVideo(first, AUTHOR, "A title", "A text", UPLOADED_AT))
    await ready(MarkVideoReady(first, PLAYER_DATA, ready_at=READY_AT))
    await ready(MarkVideoReady(second, PLAYER_DATA, ready_at=READY_AT))
    await register(RegisterUploadedVideo(second, AUTHOR, "A title", "A text", UPLOADED_AT))

    assert {k: v.status for k, v in database.videos.items()} == {first: VideoStatus.READY, second: VideoStatus.READY}
    assert database.videos[first].title == database.videos[second].title == "A title"


async def test_a_failure_of_a_video_that_is_ready_is_answered_and_logged_and_changes_nothing(
    database, handlers, caplog
):
    _, ready, failed = handlers
    video_id = uuid7()
    await ready(MarkVideoReady(video_id, PLAYER_DATA, ready_at=READY_AT))

    with caplog.at_level(logging.WARNING):
        await failed(MarkVideoFailed(video_id, "transcoding_failed", "again"))

    assert database.videos[video_id].status == VideoStatus.READY
    assert str(video_id) in caplog.text


def other_writer_wins(ready: MarkVideoReadyHandler, video_id: UUID, times: int | None = None):
    """A stand-in for `get` after which another handler stores a new event of the video before this one can save:
    `times` times, or always when it is None."""
    original = InMemoryVideos.get
    seen = itertools.count(1)
    competing = False

    async def get(self, requested):
        nonlocal competing
        video = await original(self, requested)
        number = next(seen)
        if not competing and (times is None or number <= times):
            competing = True  # the other handler loads the video through the same `get`
            try:
                await ready(MarkVideoReady(video_id, replace(PLAYER_DATA, duration_seconds=float(number)), READY_AT))
            finally:
                competing = False
        return video

    return patch.object(InMemoryVideos, "get", get)


async def test_a_change_decided_from_old_events_is_decided_again_and_both_changes_stay(database, handlers):
    """The upload and the processing of one video are handled at the same moment: the one that loses finds the events
    of the other and is decided again after them."""
    register, ready, _ = handlers
    video_id = uuid7()

    with other_writer_wins(ready, video_id, times=1):
        await register(RegisterUploadedVideo(video_id, AUTHOR, "A title", "A text", UPLOADED_AT))

    video = database.videos[video_id]
    assert (video.status, video.title, video.version) == (VideoStatus.READY, "A title", 2)


async def test_a_change_that_keeps_meeting_a_concurrent_one_gives_up_after_a_few_attempts(database, handlers):
    register, ready, _ = handlers
    video_id = uuid7()

    with other_writer_wins(ready, video_id), pytest.raises(ConcurrentChange):
        await register(RegisterUploadedVideo(video_id, AUTHOR, "A title", "A text", UPLOADED_AT))

    assert database.videos[video_id].title is None  # the upload never got in


async def test_the_author_changes_the_text_through_the_command_and_somebody_else_does_not(database, handlers):
    register, _, _ = handlers
    video_id = uuid7()
    await register(RegisterUploadedVideo(video_id, AUTHOR, "A title", "A text", UPLOADED_AT))
    change = ChangeVideoDetailsHandler(lambda: InMemoryUnitOfWork(database))

    await change(ChangeVideoDetails(video_id, AUTHOR, "A better title", "A better text"))
    with pytest.raises(NotTheAuthor):
        await change(ChangeVideoDetails(video_id, uuid7(), "Hijacked", "Hijacked"))

    video = database.videos[video_id]
    assert (video.title, video.description, video.version) == ("A better title", "A better text", 2)


async def test_a_video_nobody_knows_cannot_be_changed(database):
    change = ChangeVideoDetailsHandler(lambda: InMemoryUnitOfWork(database))

    with pytest.raises(UnknownVideo):
        await change(ChangeVideoDetails(uuid7(), AUTHOR, "A title", ""))

    assert database.streams == {}  # nothing was made of it


async def test_a_video_that_failed_and_can_be_helped_is_processing_again_when_the_request_comes(database, handlers):
    register, _, failed = handlers
    video_id = uuid7()
    await register(RegisterUploadedVideo(video_id, AUTHOR, "A title", "A text", UPLOADED_AT))
    await failed(MarkVideoFailed(video_id, "retries_exhausted", "3 attempts failed"))

    await RestartProcessingHandler(lambda: InMemoryUnitOfWork(database))(RestartProcessing(video_id))

    assert database.videos[video_id].status == VideoStatus.UPLOADED


async def test_a_request_for_a_video_nobody_knows_is_ignored(database):
    await RestartProcessingHandler(lambda: InMemoryUnitOfWork(database))(RestartProcessing(uuid7()))

    assert database.videos == {}
