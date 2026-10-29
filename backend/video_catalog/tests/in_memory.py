"""In-memory implementations of the interfaces of the application (the rule for unit tests: no database, no mocks)."""

from dataclasses import dataclass, field
from typing import Self
from uuid import UUID

from video_catalog.domain.video import Video


@dataclass
class InMemoryDatabase:
    """What is committed."""

    videos: dict[UUID, Video] = field(default_factory=dict)


class InMemoryVideos:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, Video] = {}

    async def get(self, video_id: UUID) -> Video:
        known = {**self._database.videos, **self.staged}.get(video_id)
        return known if known is not None else Video.new(video_id)

    async def save(self, video: Video) -> None:
        self.staged[video.video_id] = video


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.videos = InMemoryVideos(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        self._database.videos.update(self.videos.staged)
