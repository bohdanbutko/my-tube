from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from video_catalog.domain.player_data import Rendition


class VideoNotFound(Exception):
    """There is no page for this video: it is unknown, not ready, failed, or not described yet."""


@dataclass(frozen=True)
class VideoPage:
    video_id: UUID
    title: str
    description: str
    author_id: UUID
    ready_at: datetime
    duration_seconds: float
    bucket: str
    master_playlist_key: str
    preview_key: str
    renditions: tuple[Rendition, ...]


class VideoPageReadModel(Protocol):
    async def find(self, video_id: UUID) -> VideoPage | None:
        """The page of a video that is ready and described (the same videos the feed shows), else None."""
        ...


@dataclass(frozen=True)
class GetVideoPage:
    video_id: UUID


class GetVideoPageHandler:
    def __init__(self, pages: VideoPageReadModel) -> None:
        self._pages = pages

    async def __call__(self, query: GetVideoPage) -> VideoPage:
        page = await self._pages.find(query.video_id)
        if page is None:
            raise VideoNotFound(query.video_id)
        return page
