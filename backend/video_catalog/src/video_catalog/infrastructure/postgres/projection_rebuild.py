from itertools import groupby

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from video_catalog.domain.video import Video
from video_catalog.infrastructure.postgres.event_records import from_record
from video_catalog.infrastructure.postgres.projection import VideosTableProjection
from video_catalog.infrastructure.postgres.tables import video_events, videos


async def rebuild_projection(engine: AsyncEngine) -> int:
    """Makes the table `videos` again from the event store: every video is replayed from its events and written by the
    same code that writes it on every change. One transaction, so a reader sees the old rows or the new ones, and a row
    that disagreed with the events, or has none, does not survive. Returns the number of videos."""
    async with AsyncSession(engine) as session, session.begin():
        await session.execute(delete(videos))
        projection = VideosTableProjection(session)
        events = (
            await session.execute(
                select(
                    video_events.c.video_id, video_events.c.type, video_events.c.schema_version, video_events.c.data
                ).order_by(video_events.c.video_id, video_events.c.version)
            )
        ).all()
        count = 0
        for video_id, stream in groupby(events, key=lambda row: row.video_id):
            await projection.update(
                Video.replay(video_id, [from_record(row.type, row.schema_version, row.data) for row in stream])
            )
            count += 1
    return count
