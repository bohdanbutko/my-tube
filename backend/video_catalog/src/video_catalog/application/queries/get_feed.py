from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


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
        page = found[: query.limit]
        last = page[-1] if len(found) > query.limit else None
        return FeedPage(tuple(page), FeedCursor(last.ready_at, last.video_id) if last else None)
