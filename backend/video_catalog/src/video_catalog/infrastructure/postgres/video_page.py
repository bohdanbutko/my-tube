from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from video_catalog.application.queries.get_video_page import VideoPage
from video_catalog.domain.player_data import Rendition
from video_catalog.domain.video import VideoStatus
from video_catalog.infrastructure.postgres.tables import videos


class PostgresVideoPageReadModel:
    """The page of a video read straight from the table, without the aggregate (the read side of decision 0038)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def find(self, video_id: UUID) -> VideoPage | None:
        query = select(videos).where(
            videos.c.video_id == video_id,
            videos.c.status == VideoStatus.READY.value,
            videos.c.author_id.is_not(None),
        )
        async with self._sessions() as session:
            row = (await session.execute(query)).mappings().one_or_none()
        if row is None:
            return None
        return VideoPage(
            video_id=row["video_id"],
            title=row["title"],
            description=row["description"],
            author_id=row["author_id"],
            ready_at=row["ready_at"],
            duration_seconds=row["duration_seconds"],
            bucket=row["bucket"],
            master_playlist_key=row["master_playlist_key"],
            preview_key=row["preview_key"],
            renditions=tuple(Rendition(**rendition) for rendition in row["renditions"]),
        )
