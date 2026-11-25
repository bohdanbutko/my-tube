"""In-memory implementations of the interfaces of the application (the rule for unit tests: no database, no mocks)."""

from dataclasses import dataclass, field
from typing import Self
from uuid import UUID

from video_catalog.application.queries.get_feed import FeedCursor, FeedItem
from video_catalog.application.queries.get_my_videos import MyVideo, MyVideosCursor
from video_catalog.application.queries.get_video_page import VideoPage
from video_catalog.domain.errors import ConcurrentChange
from video_catalog.domain.events import VideoEvent
from video_catalog.domain.video import Video


@dataclass
class InMemoryDatabase:
    """What is committed: the events of each video, as the event store keeps them."""

    streams: dict[UUID, list[VideoEvent]] = field(default_factory=dict)

    @property
    def videos(self) -> dict[UUID, Video]:
        return {video_id: Video.replay(video_id, events) for video_id, events in self.streams.items()}


class InMemoryVideos:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, list[VideoEvent]] = {}

    async def get(self, video_id: UUID) -> Video:
        return Video.replay(video_id, self._database.streams.get(video_id, []))

    async def save(self, video: Video) -> None:
        if not video.new_events:
            return
        stored = self._database.streams.get(video.video_id, [])
        if len(stored) != video.version - len(video.new_events):
            raise ConcurrentChange(f"the video {video.video_id} was changed meanwhile")
        self.staged[video.video_id] = [*stored, *video.new_events]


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
        self._database.streams.update(self.videos.staged)


class InMemoryFeed:
    """The ready videos a feed shows; it keeps them in the order a real feed has (newest first, then by id)."""

    def __init__(self, items: list[FeedItem] | None = None) -> None:
        self.items = items or []
        self.asked: list[tuple[FeedCursor | None, int]] = []

    async def after(self, cursor: FeedCursor | None, limit: int) -> list[FeedItem]:
        self.asked.append((cursor, limit))
        ordered = sorted(self.items, key=lambda item: (item.ready_at, item.video_id), reverse=True)
        if cursor is not None:
            ordered = [item for item in ordered if (item.ready_at, item.video_id) < (cursor.ready_at, cursor.video_id)]
        return ordered[:limit]


class InMemoryVideoPages:
    def __init__(self, pages: list[VideoPage] | None = None) -> None:
        self._pages = {page.video_id: page for page in pages or []}

    async def find(self, video_id: UUID) -> VideoPage | None:
        return self._pages.get(video_id)


class InMemoryMyVideos:
    """The videos of authors; like the real read model it gives one author's, newest upload first, then by id."""

    def __init__(self, videos: list[tuple[UUID, MyVideo]] | None = None) -> None:
        self.videos = videos or []  # (author, video)
        self.asked: list[tuple[UUID, MyVideosCursor | None, int]] = []

    async def after(self, author_id: UUID, cursor: MyVideosCursor | None, limit: int) -> list[MyVideo]:
        self.asked.append((author_id, cursor, limit))
        own = sorted(
            (v for a, v in self.videos if a == author_id), key=lambda v: (v.uploaded_at, v.video_id), reverse=True
        )
        if cursor is not None:
            own = [v for v in own if (v.uploaded_at, v.video_id) < (cursor.uploaded_at, cursor.video_id)]
        return own[:limit]
