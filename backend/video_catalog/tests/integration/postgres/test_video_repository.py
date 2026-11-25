import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
from sqlalchemy import text

from video_catalog.application.commands.change_video import change_video
from video_catalog.domain.errors import ConcurrentChange
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video, VideoStatus
from video_catalog.infrastructure.postgres.tables import video_events, videos
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

pytestmark = pytest.mark.integration

READY_AT = datetime(2026, 10, 29, 12, 0, 0, 123456, tzinfo=UTC)
AUTHOR = uuid7()
UPLOADED_AT = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)
PLAYER_DATA = PlayerData(
    bucket="processed-videos",
    master_playlist_key="v/hls/master.m3u8",
    preview_key="v/preview.jpg",
    duration_seconds=12.5,
    renditions=(
        Rendition("1080p", 1920, 1080, 5_128_000, "v/hls/1080p/index.m3u8"),
        Rendition("360p", 640, 360, 928_000, "v/hls/360p/index.m3u8"),
    ),
)


async def test_a_video_nobody_has_mentioned_comes_back_new(unit_of_work: Callable[[], PostgresUnitOfWork]):
    video_id = uuid7()

    async with unit_of_work() as uow:
        assert await uow.videos.get(video_id) == Video.new(video_id)


async def test_leaving_without_a_commit_saves_nothing_not_even_the_empty_video(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine
):
    async with unit_of_work() as uow:
        video = await uow.videos.get(uuid7())
        await uow.videos.save(video.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT))

    assert await rows(engine, videos) == []


async def test_a_video_comes_back_with_all_it_had(unit_of_work: Callable[[], PostgresUnitOfWork]):
    video_id = uuid7()
    async with unit_of_work() as uow:
        video = await uow.videos.get(video_id)
        await uow.videos.save(
            video.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT).mark_ready(PLAYER_DATA, READY_AT)
        )
        await uow.commit()

    async with unit_of_work() as uow:
        saved = await uow.videos.get(video_id)

    assert (saved.status, saved.author_id, saved.title, saved.description, saved.uploaded_at) == (
        VideoStatus.READY,
        AUTHOR,
        "A title",
        "A text",
        UPLOADED_AT,
    )
    assert (saved.player_data, saved.ready_at) == (PLAYER_DATA, READY_AT)


async def test_a_video_that_failed_comes_back_with_the_reason(unit_of_work: Callable[[], PostgresUnitOfWork], engine):
    video_id = uuid7()
    async with unit_of_work() as uow:
        await uow.videos.save((await uow.videos.get(video_id)).mark_failed("not_a_video", "no video stream"))
        await uow.commit()

    async with unit_of_work() as uow:
        saved = await uow.videos.get(video_id)

    assert (saved.status, saved.failure_reason, saved.failure_message, saved.player_data) == (
        VideoStatus.FAILED,
        "not_a_video",
        "no video stream",
        None,
    )
    async with engine.connect() as connection:  # no player data is an empty column, not a JSON null
        assert (await connection.execute(text("SELECT renditions IS NULL FROM videos"))).scalar_one()


async def test_the_events_are_stored_in_order_with_their_versions_and_the_row_of_the_screens_follows(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine
):
    video_id = uuid7()
    async with unit_of_work() as uow:
        video = await uow.videos.get(video_id)
        await uow.videos.save(
            video.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT).mark_ready(PLAYER_DATA, READY_AT)
        )
        await uow.commit()

    stored = await rows(engine, video_events)
    assert [(row["version"], row["type"]) for row in sorted(stored, key=lambda row: row["version"])] == [
        (1, "UploadRegistered"),
        (2, "VideoBecameReady"),
    ]
    [projected] = await rows(engine, videos)
    assert (projected["video_id"], projected["status"], projected["title"]) == (video_id, "ready", "A title")


async def test_a_change_decided_from_old_events_is_refused_and_stores_nothing(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine
):
    video_id = uuid7()
    async with unit_of_work() as first, unit_of_work() as second:
        before_first = await first.videos.get(video_id)
        before_second = await second.videos.get(video_id)  # both have read the same (empty) events

        await first.videos.save(before_first.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT))
        await first.commit()
        with pytest.raises(ConcurrentChange):
            await second.videos.save(before_second.mark_ready(PLAYER_DATA, READY_AT))

    assert [row["type"] for row in await rows(engine, video_events)] == ["UploadRegistered"]


@pytest.mark.parametrize("saved_before", [False, True], ids=["new-video", "video-already-saved"])
async def test_two_commands_at_the_same_moment_both_stay(
    unit_of_work: Callable[[], PostgresUnitOfWork], saved_before: bool
):
    """The upload and the processing of one video are handled together: the one that finds the stream moved is decided
    again after the other, and nothing is lost."""
    video_id = uuid7()
    if saved_before:
        await change_video(unit_of_work, video_id, lambda video: video.mark_failed("transcoding_failed", "once"))

    await asyncio.gather(
        change_video(
            unit_of_work, video_id, lambda video: video.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT)
        ),
        change_video(unit_of_work, video_id, lambda video: video.mark_ready(PLAYER_DATA, READY_AT)),
    )

    async with unit_of_work() as uow:
        final = await uow.videos.get(video_id)
    assert (final.status, final.title, final.player_data) == (VideoStatus.READY, "A title", PLAYER_DATA)
    assert final.version == (3 if saved_before else 2)
