from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from video_processing.adapters.outbound.postgres.tables import processing_jobs
from video_processing.domain.job import JobStatus, RawFile, TranscodingJob


class PostgresJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_if_absent(self, job: TranscodingJob) -> TranscodingJob:
        # One statement decides: two events at the same moment cannot both add the job.
        await self._session.execute(
            insert(processing_jobs)
            .values(
                video_id=job.video_id,
                bucket=job.source.bucket,
                object_key=job.source.key,
                content_type=job.source.content_type,
                size=job.source.size,
                status=job.status.value,
                created_at=job.created_at,
                enqueued_at=job.enqueued_at,
            )
            .on_conflict_do_nothing(index_elements=["video_id"])
        )
        row = (
            (await self._session.execute(select(processing_jobs).where(processing_jobs.c.video_id == job.video_id)))
            .mappings()
            .one()
        )
        return TranscodingJob(
            video_id=row["video_id"],
            source=RawFile(row["bucket"], row["object_key"], row["content_type"], row["size"]),
            status=JobStatus(row["status"]),
            created_at=row["created_at"],
            enqueued_at=row["enqueued_at"],
        )

    async def mark_enqueued(self, video_id: UUID, at: datetime) -> None:
        await self._session.execute(
            update(processing_jobs)
            .where(processing_jobs.c.video_id == video_id, processing_jobs.c.enqueued_at.is_(None))
            .values(enqueued_at=at)
        )
