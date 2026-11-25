import logging
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from video_catalog.application.commands.mark_video_failed import MarkVideoFailed, MarkVideoFailedHandler
from video_catalog.application.commands.mark_video_ready import MarkVideoReady, MarkVideoReadyHandler
from video_catalog.application.commands.register_uploaded_video import (
    RegisterUploadedVideo,
    RegisterUploadedVideoHandler,
)
from video_catalog.domain.video import PlayerData, VideoStatus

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
