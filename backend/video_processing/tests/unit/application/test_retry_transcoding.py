from dataclasses import replace
from uuid import UUID, uuid7

import pytest
from in_memory import NOW, RAW, FakeQueue, InMemoryDatabase, InMemoryUnitOfWork, processing

from video_processing.application.errors import QueueUnavailable
from video_processing.application.retry_transcoding import RetryTranscoding
from video_processing.domain.events import FailureReason
from video_processing.domain.job import JobStatus, TranscodingJob


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture
def retry(database: InMemoryDatabase, queue: FakeQueue) -> RetryTranscoding:
    return RetryTranscoding(lambda: InMemoryUnitOfWork(database), queue, lambda: NOW)


def a_failed_job(database: InMemoryDatabase, reason: FailureReason = FailureReason.RETRIES_EXHAUSTED) -> UUID:
    video_id = uuid7()
    job = processing(TranscodingJob.new(video_id, RAW, NOW).enqueued(NOW)).fail(reason, NOW)
    database.jobs[video_id] = replace(job, attempts=3)
    return video_id


async def test_a_failed_job_that_can_be_helped_goes_back_to_the_queue_once_however_often_it_is_asked(
    retry: RetryTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id = a_failed_job(database)

    await retry(video_id)
    await retry(video_id)  # the event arrives twice

    job = database.jobs[video_id]
    assert (job.status, job.attempts, job.failure_reason, job.enqueued_at) == (JobStatus.QUEUED, 0, None, NOW)
    assert queue.messages == [video_id]


@pytest.mark.parametrize("what", ["file-is-the-problem", "ready", "processing", "queued", "unknown"])
async def test_a_job_that_cannot_be_helped_or_did_not_fail_is_left_as_it_is(
    retry: RetryTranscoding, database: InMemoryDatabase, queue: FakeQueue, what: str
):
    video_id = uuid7()
    if what == "file-is-the-problem":
        video_id = a_failed_job(database, FailureReason.NOT_A_VIDEO)
    elif what != "unknown":
        job = TranscodingJob.new(video_id, RAW, NOW).enqueued(NOW)
        database.jobs[video_id] = {"queued": job, "processing": processing(job), "ready": processing(job).finish(NOW)}[
            what
        ]
    before = database.jobs.get(video_id)

    await retry(video_id)

    assert database.jobs.get(video_id) == before
    assert queue.messages == []


async def test_when_the_queue_is_down_the_job_is_kept_and_the_next_delivery_puts_it_in_the_queue(
    retry: RetryTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id = a_failed_job(database)
    queue.down = True
    with pytest.raises(QueueUnavailable):
        await retry(video_id)  # the consumer stops, and the event is delivered again
    assert (database.jobs[video_id].status, database.jobs[video_id].enqueued_at) == (JobStatus.QUEUED, None)

    queue.down = False
    await retry(video_id)

    assert queue.messages == [video_id]
    assert database.jobs[video_id].enqueued_at == NOW
