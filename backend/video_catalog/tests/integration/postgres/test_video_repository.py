import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
from sqlalchemy import text

from video_catalog.domain.video import PlayerData, Rendition, Video, VideoStatus
from video_catalog.infrastructure.postgres.tables import videos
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


@pytest.mark.parametrize("saved_before", [False, True], ids=["new-video", "video-already-saved"])
async def test_two_changes_of_one_video_one_after_the_other_both_stay(
    unit_of_work: Callable[[], PostgresUnitOfWork], saved_before: bool
):
    """Both events of a video may be handled at the same moment: the second waits for the first and sees its part."""
    video_id = uuid7()
    if saved_before:  # the row exists, so only the lock of the row makes the second wait
        async with unit_of_work() as uow:
            await uow.videos.save(await uow.videos.get(video_id))
            await uow.commit()

    async with unit_of_work() as first, unit_of_work() as second:
        before = await first.videos.get(video_id)  # holds the video until the first one ends
        waiting = asyncio.create_task(second.videos.get(video_id))
        await asyncio.sleep(0.5)
        assert not waiting.done()

        await first.videos.save(before.register_upload(AUTHOR, "A title", "A text", UPLOADED_AT))
        await first.commit()
        await second.videos.save((await waiting).mark_ready(PLAYER_DATA, READY_AT))
        await second.commit()

    async with unit_of_work() as uow:
        final = await uow.videos.get(video_id)
    assert (final.status, final.title, final.player_data) == (VideoStatus.READY, "A title", PLAYER_DATA)
