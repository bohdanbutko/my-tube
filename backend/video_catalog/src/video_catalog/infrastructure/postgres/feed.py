from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from video_catalog.application.queries.get_feed import FeedCursor, FeedItem
from video_catalog.domain.video import VideoStatus
from video_catalog.infrastructure.postgres.tables import videos


class PostgresFeedReadModel:
    """The feed read straight from the table, without the aggregate (the read side of decision 0038)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def after(self, cursor: FeedCursor | None, limit: int) -> list[FeedItem]:
        # Hidden until the upload event has been read: only then the video has an author and a title.
        query = (
            select(
                videos.c.video_id,
                videos.c.title,
                videos.c.author_id,
                videos.c.bucket,
                videos.c.preview_key,
                videos.c.master_playlist_key,
                videos.c.duration_seconds,
                videos.c.ready_at,
            )
            .where(videos.c.status == VideoStatus.READY.value, videos.c.author_id.is_not(None))
            .order_by(videos.c.ready_at.desc(), videos.c.video_id.desc())
            .limit(limit)
        )
        if cursor is not None:
            query = query.where(tuple_(videos.c.ready_at, videos.c.video_id) < (cursor.ready_at, cursor.video_id))
        async with self._sessions() as session:
            return [FeedItem(**row) for row in (await session.execute(query)).mappings()]
