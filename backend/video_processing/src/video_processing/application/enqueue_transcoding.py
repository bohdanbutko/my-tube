from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from video_processing.application.ports import JobQueue, UnitOfWork
from video_processing.domain.job import JobStatus, RawFile, TranscodingJob


class EnqueueTranscoding:
    """A video was uploaded: it gets a job, and the job goes to the queue of the workers (E5-S1).

    Kafka delivers an event at least once, so this is safe to repeat: the job is kept by the id of the video, and a job
    that is in the queue already (or beyond it) is not put there again. The database and the queue are two places, so
    the order matters: first the job is saved, then it is put in the queue, then that is written down. A stop between
    the last two puts the job in the queue a second time when the event comes again, which a worker skips.
    """

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], queue: JobQueue, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._queue = queue
        self._now = now

    async def __call__(self, video_id: UUID, source: RawFile) -> None:
        async with self._unit_of_work() as unit_of_work:
            job = await unit_of_work.jobs.add_if_absent(TranscodingJob.new(video_id, source, self._now()))
            await unit_of_work.commit()
        if job.status != JobStatus.QUEUED or job.enqueued_at is not None:
            return
        await self._queue.enqueue(video_id)
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.jobs.mark_enqueued(video_id, self._now())
            await unit_of_work.commit()
