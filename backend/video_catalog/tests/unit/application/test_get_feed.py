from datetime import UTC, datetime, timedelta
from uuid import UUID

from in_memory import InMemoryFeed

from video_catalog.application.queries.get_feed import FeedCursor, FeedItem, GetFeed, GetFeedHandler

NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = UUID("0191a0de-0000-7000-8000-0000000000aa")


def item(number: int) -> FeedItem:
    """Video `number` became ready `number` minutes after NOW: a greater number is a newer video."""
    return FeedItem(
        video_id=UUID(f"0191a0de-0000-7000-8000-{number:012d}"),
        title=f"Video {number}",
        author_id=AUTHOR,
        bucket="processed-videos",
        preview_key=f"{number}/preview.jpg",
        master_playlist_key=f"{number}/hls/master.m3u8",
        duration_seconds=12.5,
        ready_at=NOW + timedelta(minutes=number),
    )


async def test_an_empty_catalog_gives_an_empty_page_without_a_next_one():
    page = await GetFeedHandler(InMemoryFeed())(GetFeed(cursor=None, limit=20))

    assert (page.items, page.next_cursor) == ((), None)


async def test_the_newest_videos_come_first_and_a_page_that_is_not_the_last_names_where_the_next_one_starts():
    handler = GetFeedHandler(InMemoryFeed([item(n) for n in range(1, 6)]))

    page = await handler(GetFeed(cursor=None, limit=2))

    assert [i.title for i in page.items] == ["Video 5", "Video 4"]
    assert page.next_cursor == FeedCursor(item(4).ready_at, item(4).video_id)


async def test_the_next_page_continues_after_the_cursor_to_the_end_without_a_repeat_or_a_gap():
    handler = GetFeedHandler(InMemoryFeed([item(n) for n in range(1, 6)]))

    titles, cursor = [], None
    while True:
        page = await handler(GetFeed(cursor=cursor, limit=2))
        titles += [i.title for i in page.items]
        cursor = page.next_cursor
        if cursor is None:
            break

    assert titles == ["Video 5", "Video 4", "Video 3", "Video 2", "Video 1"]


async def test_a_page_that_ends_exactly_with_the_catalog_has_no_next_one():
    page = await GetFeedHandler(InMemoryFeed([item(1), item(2)]))(GetFeed(cursor=None, limit=2))

    assert (len(page.items), page.next_cursor) == (2, None)


async def test_the_read_model_is_asked_for_one_video_more_than_the_page_to_know_whether_there_is_a_next_page():
    feed = InMemoryFeed([item(1)])

    await GetFeedHandler(feed)(GetFeed(cursor=None, limit=20))

    assert feed.asked == [(None, 21)]
