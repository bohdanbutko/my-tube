from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from video_catalog.application.queries.get_my_videos import MyVideo, MyVideosCursor
from video_catalog.domain.video import VideoStatus
from video_catalog.infrastructure.postgres.tables import videos


class PostgresMyVideosReadModel:
    """The videos of one author read straight from the table, in any status (the read side of decision 0038)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def after(self, author_id: UUID, cursor: MyVideosCursor | None, limit: int) -> list[MyVideo]:
        query = (
            select(
                videos.c.video_id,
                videos.c.title,
                videos.c.status,
                videos.c.uploaded_at,
                videos.c.bucket,
                videos.c.preview_key,
                videos.c.duration_seconds,
                videos.c.failure_reason,
                videos.c.failure_retryable,
            )
            .where(videos.c.author_id == author_id)
            .order_by(videos.c.uploaded_at.desc(), videos.c.video_id.desc())
            .limit(limit)
        )
        if cursor is not None:
            query = query.where(tuple_(videos.c.uploaded_at, videos.c.video_id) < (cursor.uploaded_at, cursor.video_id))
        async with self._sessions() as session:
            rows = (await session.execute(query)).mappings().all()
        return [
            MyVideo(
                video_id=row["video_id"],
                title=row["title"],
                status=VideoStatus(row["status"]),
                uploaded_at=row["uploaded_at"],
                bucket=row["bucket"],
                preview_key=row["preview_key"],
                duration_seconds=row["duration_seconds"],
                failure_reason=row["failure_reason"],
                retryable=row["failure_retryable"],
            )
            for row in rows
        ]
