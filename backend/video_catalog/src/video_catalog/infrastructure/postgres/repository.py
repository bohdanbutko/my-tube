from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from video_catalog.domain.errors import ConcurrentChange
from video_catalog.domain.video import Video
from video_catalog.infrastructure.postgres.event_records import from_record, to_record
from video_catalog.infrastructure.postgres.projection import VideosTableProjection
from video_catalog.infrastructure.postgres.tables import video_events


class PostgresVideoRepository:
    """The videos as the events in the event store (0040)."""

    def __init__(self, session: AsyncSession, projection: VideosTableProjection) -> None:
        self._session = session
        self._projection = projection

    async def get(self, video_id: UUID) -> Video:
        query = (
            select(video_events.c.type, video_events.c.schema_version, video_events.c.data)
            .where(video_events.c.video_id == video_id)
            .order_by(video_events.c.version)
        )
        rows = (await self._session.execute(query)).all()
        return Video.replay(video_id, [from_record(event_type, version, data) for event_type, version, data in rows])

    async def save(self, video: Video) -> None:
        if not video.new_events:
            return
        first_version = video.version - len(video.new_events) + 1
        records = [to_record(event) for event in video.new_events]
        rows = [
            {
                "video_id": video.video_id,
                "version": first_version + offset,
                "type": event_type,
                "schema_version": schema_version,
                "data": data,
            }
            for offset, (event_type, schema_version, data) in enumerate(records)
        ]
        try:
            await self._session.execute(insert(video_events), rows)
        except IntegrityError as error:
            # Somebody stored the version this change wanted to be, so it was decided from events that are old now.
            if isinstance(error.orig, UniqueViolation):
                raise ConcurrentChange(f"the video {video.video_id} was changed meanwhile") from error
            raise
        await self._projection.update(video)
