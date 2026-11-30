from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from video_catalog.application.pagination import cut_page


@dataclass(frozen=True)
class FeedCursor:
    """Where a page of the feed ends: the next one starts after this video."""

    ready_at: datetime
    video_id: UUID


@dataclass(frozen=True)
class FeedItem:
    video_id: UUID
    title: str
    author_id: UUID
    bucket: str
    preview_key: str
    master_playlist_key: str  # in the same bucket; the card of the feed plays the start of it when the pointer rests
    duration_seconds: float
    ready_at: datetime


@dataclass(frozen=True)
class FeedPage:
    items: tuple[FeedItem, ...]
    next_cursor: FeedCursor | None


class FeedReadModel(Protocol):
    async def after(self, cursor: FeedCursor | None, limit: int) -> list[FeedItem]:
        """The ready videos that are described, newest first (by the time they became ready, then by id), those after
        the cursor, at most `limit`."""
        ...


@dataclass(frozen=True)
class GetFeed:
    cursor: FeedCursor | None
    limit: int


class GetFeedHandler:
    def __init__(self, feed: FeedReadModel) -> None:
        self._feed = feed

    async def __call__(self, query: GetFeed) -> FeedPage:
        found = await self._feed.after(query.cursor, query.limit + 1)  # one more tells whether a next page exists
        items, next_cursor = cut_page(found, query.limit, lambda item: FeedCursor(item.ready_at, item.video_id))
        return FeedPage(items, next_cursor)
