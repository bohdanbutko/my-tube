from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from video_processing.adapters.outbound.postgres.tables import processing_jobs
from video_processing.domain.events import FailureReason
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
        found = await self.find(job.video_id)
        assert found is not None  # it was added above or was there before
        return found

    async def find(self, video_id: UUID, lock: bool = False) -> TranscodingJob | None:
        query = select(processing_jobs).where(processing_jobs.c.video_id == video_id)
        if lock:
            query = query.with_for_update()
        row = (await self._session.execute(query)).mappings().first()
        if row is None:
            return None
        return TranscodingJob(
            video_id=row["video_id"],
            source=RawFile(row["bucket"], row["object_key"], row["content_type"], row["size"]),
            status=JobStatus(row["status"]),
            created_at=row["created_at"],
            enqueued_at=row["enqueued_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            failure_reason=FailureReason(row["failure_reason"]) if row["failure_reason"] else None,
            attempts=row["attempts"],
        )

    async def update(self, job: TranscodingJob) -> None:
        await self._session.execute(
            update(processing_jobs)
            .where(processing_jobs.c.video_id == job.video_id)
            .values(
                status=job.status.value,
                enqueued_at=job.enqueued_at,  # every update follows a find that locked the row, so nothing is lost
                started_at=job.started_at,
                finished_at=job.finished_at,
                failure_reason=job.failure_reason.value if job.failure_reason else None,
                attempts=job.attempts,
            )
        )

    async def mark_requeued(self, video_id: UUID, at: datetime) -> None:
        await self._session.execute(
            update(processing_jobs).where(processing_jobs.c.video_id == video_id).values(enqueued_at=at)
        )

    async def queued_before(self, moment: datetime, limit: int) -> list[UUID]:
        last_queued = func.coalesce(processing_jobs.c.enqueued_at, processing_jobs.c.created_at)
        query = (
            select(processing_jobs.c.video_id)
            .where(processing_jobs.c.status == JobStatus.QUEUED.value, last_queued < moment)
            .order_by(last_queued)
            .limit(limit)
        )
        return list((await self._session.execute(query)).scalars())

    async def mark_enqueued(self, video_id: UUID, at: datetime) -> None:
        await self._session.execute(
            update(processing_jobs)
            .where(processing_jobs.c.video_id == video_id, processing_jobs.c.enqueued_at.is_(None))
            .values(enqueued_at=at)
        )
