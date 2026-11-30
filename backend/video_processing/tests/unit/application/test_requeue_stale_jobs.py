from datetime import timedelta
from uuid import UUID, uuid7

import pytest
from in_memory import NOW, RAW, FakeQueue, InMemoryDatabase, InMemoryUnitOfWork, processing

from video_processing.application.errors import QueueUnavailable
from video_processing.application.requeue_stale_jobs import RequeueStaleJobs
from video_processing.domain.job import JobStatus, TranscodingJob

AFTER = timedelta(minutes=30)


def a_job(database: InMemoryDatabase, *, enqueued: timedelta | None, status: JobStatus = JobStatus.QUEUED) -> UUID:
    """A job whose message was put in the queue `enqueued` ago (never, when None)."""
    video_id = uuid7()
    job = TranscodingJob.new(video_id, RAW, NOW - timedelta(hours=5))
    if enqueued is not None:
        job = job.enqueued(NOW - enqueued)
    if status == JobStatus.PROCESSING:
        job = processing(job)
    database.jobs[video_id] = job
    return video_id


def reconciler(database: InMemoryDatabase, queue: FakeQueue) -> RequeueStaleJobs:
    return RequeueStaleJobs(lambda: InMemoryUnitOfWork(database), queue, lambda: NOW, AFTER)


async def test_a_job_that_waited_in_the_queue_too_long_is_put_in_it_again_and_the_time_is_written_down():
    database, queue = InMemoryDatabase(), FakeQueue()
    lost = a_job(database, enqueued=timedelta(hours=2))

    assert await reconciler(database, queue)() == 1

    assert queue.messages == [lost]
    assert database.jobs[lost].enqueued_at == NOW  # so the next round leaves it alone
    assert await reconciler(database, queue)() == 0


async def test_a_job_that_never_reached_the_queue_is_put_in_it_once_it_is_old_enough():
    database, queue = InMemoryDatabase(), FakeQueue()
    never = a_job(database, enqueued=None)

    await reconciler(database, queue)()

    assert queue.messages == [never]


@pytest.mark.parametrize(
    ("enqueued", "status"),
    [
        (timedelta(minutes=5), JobStatus.QUEUED),  # still on its way
        (timedelta(hours=2), JobStatus.PROCESSING),  # a worker has it
    ],
    ids=["queued-recently", "being-processed"],
)
async def test_a_job_that_is_not_lost_is_left_alone(enqueued: timedelta, status: JobStatus):
    database, queue = InMemoryDatabase(), FakeQueue()
    a_job(database, enqueued=enqueued, status=status)

    assert await reconciler(database, queue)() == 0

    assert queue.messages == []


async def test_when_the_queue_is_down_nothing_is_written_down_and_the_next_round_tries_again():
    database, queue = InMemoryDatabase(), FakeQueue()
    lost = a_job(database, enqueued=timedelta(hours=2))
    queue.down = True

    with pytest.raises(QueueUnavailable):
        await reconciler(database, queue)()

    assert database.jobs[lost].enqueued_at == NOW - timedelta(hours=2)
    queue.down = False
    assert await reconciler(database, queue)() == 1
