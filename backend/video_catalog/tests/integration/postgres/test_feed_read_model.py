from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_catalog.application.queries.get_feed import FeedCursor
from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.domain.video import Video
from video_catalog.infrastructure.postgres.feed import PostgresFeedReadModel
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 29, 12, 0, 0, 123456, tzinfo=UTC)
AUTHOR = uuid7()
UPLOADED_AT = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)


def player_data(video_id: UUID) -> PlayerData:
    return PlayerData(
        "processed-videos",
        f"{video_id}/hls/master.m3u8",
        f"{video_id}/preview.jpg",
        12.5,
        (Rendition("360p", 640, 360, 928_000, f"{video_id}/hls/360p/index.m3u8"),),
    )


async def store(unit_of_work: Callable[[], PostgresUnitOfWork], video: Video) -> Video:
    async with unit_of_work() as uow:
        await uow.videos.get(video.video_id)  # the row is made by `get`, `save` only changes it
        await uow.videos.save(video)
        await uow.commit()
    return video


async def ready(unit_of_work, minutes: int, title: str | None = "A title", video_id: UUID | None = None) -> Video:
    video_id = video_id or uuid7()
    video = Video.new(video_id).mark_ready(player_data(video_id), NOW + timedelta(minutes=minutes))
    if title is not None:
        video = video.register_upload(AUTHOR, title, "A text", UPLOADED_AT)
    return await store(unit_of_work, video)


@pytest.fixture
def feed(engine: AsyncEngine) -> PostgresFeedReadModel:
    return PostgresFeedReadModel(async_sessionmaker(engine, expire_on_commit=False))


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


async def test_the_feed_shows_the_ready_videos_newest_first_with_what_a_screen_needs(unit_of_work, feed):
    older = await ready(unit_of_work, 1, "Older")
    newer = await ready(unit_of_work, 2, "Newer")

    items = await feed.after(None, 10)

    assert [i.title for i in items] == ["Newer", "Older"]
    first = items[0]
    assert (first.video_id, first.author_id, first.bucket, first.preview_key, first.duration_seconds) == (
        newer.video_id,
        AUTHOR,
        "processed-videos",
        f"{newer.video_id}/preview.jpg",
        12.5,
    )
    assert first.master_playlist_key == f"{newer.video_id}/hls/master.m3u8"
    assert first.ready_at == NOW + timedelta(minutes=2)
    assert older.video_id in [i.video_id for i in items]


async def test_a_video_that_is_not_ready_or_not_described_yet_is_hidden(unit_of_work, feed):
    visible = await ready(unit_of_work, 1, "Visible")
    await ready(unit_of_work, 2, title=None)  # ready, but the upload event has not been read: no author, no title
    await store(unit_of_work, Video.new(uuid7()).register_upload(AUTHOR, "Still processing", "A text", UPLOADED_AT))
    await store(
        unit_of_work, Video.new(uuid7()).register_upload(AUTHOR, "Failed", "A text", UPLOADED_AT).mark_failed("x", "y")
    )

    assert [i.video_id for i in await feed.after(None, 10)] == [visible.video_id]


async def test_the_cursor_continues_after_the_video_it_names(unit_of_work, feed):
    for minute in range(1, 6):
        await ready(unit_of_work, minute, f"Video {minute}")
    everything = await feed.after(None, 10)

    after_third = await feed.after(FeedCursor(everything[2].ready_at, everything[2].video_id), 10)

    assert [i.title for i in after_third] == ["Video 2", "Video 1"]


async def test_videos_that_became_ready_at_the_same_moment_keep_one_order_and_none_is_skipped_between_pages(
    unit_of_work, feed
):
    for number in (3, 7, 1, 8, 0, 5, 2, 6, 4):  # not in the order of the ids: the order of the rows must not matter
        await ready(unit_of_work, 1, f"Same moment {number}", video_id=UUID(f"0191a0de-0000-7000-8000-{number:012d}"))

    seen, cursor = [], None
    while True:
        page = await feed.after(cursor, 4)
        seen += [i.video_id for i in page]
        if len(page) < 4:
            break
        cursor = FeedCursor(page[-1].ready_at, page[-1].video_id)

    assert seen == [UUID(f"0191a0de-0000-7000-8000-{number:012d}") for number in range(8, -1, -1)]


async def test_the_page_is_no_longer_than_the_limit(unit_of_work, feed):
    for minute in range(1, 5):
        await ready(unit_of_work, minute)

    assert len(await feed.after(None, 3)) == 3
