import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from video_processing.application.ports import JobQueue, UnitOfWork

log = logging.getLogger(__name__)

BATCH = 100


class RequeueStaleJobs:
    """Puts the jobs that have waited too long in the queue back in it: a message that was lost after it was taken
    (a broker that lost its disk, a queue that was deleted) leaves a job that is `queued` for ever.

    The message that is still there is not told apart from the lost one, so a job that only waits behind others gets a
    second message. That is harmless: a worker that finds the job taken or over answers the message and leaves it.
    """

    def __init__(
        self, unit_of_work: Callable[[], UnitOfWork], queue: JobQueue, now: Callable[[], datetime], after: timedelta
    ):
        self._unit_of_work = unit_of_work
        self._queue = queue
        self._now = now
        self._after = after

    async def __call__(self) -> int:
        async with self._unit_of_work() as unit_of_work:
            stale = await unit_of_work.jobs.queued_before(self._now() - self._after, BATCH)
        for video_id in stale:
            await self._queue.enqueue(video_id)
            async with self._unit_of_work() as unit_of_work:
                await unit_of_work.jobs.mark_requeued(video_id, self._now())
                await unit_of_work.commit()
            log.warning("the job of the video %s had waited over %s: put in the queue again", video_id, self._after)
        return len(stale)
