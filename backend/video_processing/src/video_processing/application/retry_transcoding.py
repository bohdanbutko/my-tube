import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from video_processing.application.ports import JobQueue, UnitOfWork
from video_processing.domain.job import JobStatus

log = logging.getLogger(__name__)


class RetryTranscoding:
    """The author asks for the video to be processed again (I-34). A job that failed and that could be helped goes back
    to the queue with a clean slate; anything else (the file is the problem, the job is not over, nobody knows the
    video) is left as it is.

    Safe to repeat, as Kafka delivers an event at least once: the job is saved as `queued` without the time the queue
    took it, then put in the queue, then the time is written down. A stop between the last two leaves a job that the
    next delivery puts in the queue, as `EnqueueTranscoding` does for a new one.
    """

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], queue: JobQueue, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._queue = queue
        self._now = now

    async def __call__(self, video_id: UUID) -> None:
        async with self._unit_of_work() as unit_of_work:
            job = await unit_of_work.jobs.find(video_id, lock=True)
            if job is None:
                log.warning("a retry was asked for the video %s, which has no job", video_id)
                return
            if job.status == JobStatus.FAILED and job.failure_reason and job.failure_reason.can_be_retried:
                job = job.retry()
                await unit_of_work.jobs.update(job)
                await unit_of_work.commit()
        if job.status != JobStatus.QUEUED or job.enqueued_at is not None:
            return
        await self._queue.enqueue(video_id)
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.jobs.mark_enqueued(video_id, self._now())
            await unit_of_work.commit()
