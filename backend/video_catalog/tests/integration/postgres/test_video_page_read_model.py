from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork
from video_catalog.infrastructure.postgres.video_page import PostgresVideoPageReadModel

pytestmark = pytest.mark.integration

READY_AT = datetime(2026, 10, 29, 12, 0, 0, 123456, tzinfo=UTC)
AUTHOR = uuid7()
UPLOADED_AT = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)


def player_data(video_id: UUID) -> PlayerData:
    return PlayerData(
        "processed-videos",
        f"{video_id}/hls/master.m3u8",
        f"{video_id}/preview.jpg",
        12.5,
        (
            Rendition("1080p", 1920, 1080, 5_128_000, f"{video_id}/hls/1080p/index.m3u8"),
            Rendition("360p", 640, 360, 928_000, f"{video_id}/hls/360p/index.m3u8"),
        ),
    )


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


@pytest.fixture
def pages(engine: AsyncEngine) -> PostgresVideoPageReadModel:
    return PostgresVideoPageReadModel(async_sessionmaker(engine, expire_on_commit=False))


async def store(unit_of_work, change: Callable[[Video], Video]) -> UUID:
    video_id = uuid7()
    async with unit_of_work() as uow:
        await uow.videos.save(change(await uow.videos.get(video_id)))
        await uow.commit()
    return video_id


async def test_the_page_of_a_ready_described_video_has_all_it_needs_to_show_and_to_play_it(unit_of_work, pages):
    video_id = await store(
        unit_of_work,
        lambda v: v.register_upload(AUTHOR, "Cats", "Two cats", UPLOADED_AT).mark_ready(
            player_data(v.video_id), READY_AT
        ),
    )

    page = await pages.find(video_id)

    assert page is not None
    assert (page.title, page.description, page.author_id, page.ready_at, page.duration_seconds) == (
        "Cats",
        "Two cats",
        AUTHOR,
        READY_AT,
        12.5,
    )
    assert (page.bucket, page.master_playlist_key, page.preview_key) == (
        "processed-videos",
        f"{video_id}/hls/master.m3u8",
        f"{video_id}/preview.jpg",
    )
    assert page.renditions == player_data(video_id).renditions


async def test_a_video_that_is_unknown_not_ready_failed_or_not_described_has_no_page(unit_of_work, pages):
    still_processing = await store(unit_of_work, lambda v: v.register_upload(AUTHOR, "Cats", "Two cats", UPLOADED_AT))
    failed = await store(
        unit_of_work, lambda v: v.register_upload(AUTHOR, "Cats", "Two cats", UPLOADED_AT).mark_failed("x", "y")
    )
    not_described = await store(unit_of_work, lambda v: v.mark_ready(player_data(v.video_id), READY_AT))

    for video_id in (uuid7(), still_processing, failed, not_described):
        assert await pages.find(video_id) is None
