from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from video_catalog.application.pagination import cut_page
from video_catalog.domain.video import VideoStatus


@dataclass(frozen=True)
class MyVideosCursor:
    """Where a page of "my videos" ends: the next one starts after this video."""

    uploaded_at: datetime
    video_id: UUID


@dataclass(frozen=True)
class MyVideo:
    """A video of its author, in any status: the preview and the duration exist only once it is ready, the reason only
    when it failed."""

    video_id: UUID
    title: str
    status: VideoStatus
    uploaded_at: datetime
    bucket: str | None
    preview_key: str | None
    duration_seconds: float | None
    failure_reason: str | None
    retryable: bool | None  # only a video that failed has it: whether processing it again could help


@dataclass(frozen=True)
class MyVideosPage:
    items: tuple[MyVideo, ...]
    next_cursor: MyVideosCursor | None


class MyVideosReadModel(Protocol):
    async def after(self, author_id: UUID, cursor: MyVideosCursor | None, limit: int) -> list[MyVideo]:
        """The videos of the author, newest upload first (then by id), those after the cursor, at most `limit`."""
        ...


@dataclass(frozen=True)
class GetMyVideos:
    author_id: UUID
    cursor: MyVideosCursor | None
    limit: int


class GetMyVideosHandler:
    def __init__(self, my_videos: MyVideosReadModel) -> None:
        self._my_videos = my_videos

    async def __call__(self, query: GetMyVideos) -> MyVideosPage:
        found = await self._my_videos.after(query.author_id, query.cursor, query.limit + 1)
        items, next_cursor = cut_page(found, query.limit, lambda item: MyVideosCursor(item.uploaded_at, item.video_id))
        return MyVideosPage(items, next_cursor)
