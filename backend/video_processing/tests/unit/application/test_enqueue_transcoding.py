from datetime import timedelta
from uuid import UUID, uuid7

import pytest
from in_memory import NOW, RAW, FakeQueue, InMemoryDatabase, InMemoryUnitOfWork, processing

from video_processing.application.enqueue_transcoding import EnqueueTranscoding
from video_processing.application.errors import QueueUnavailable
from video_processing.domain.job import JobStatus, TranscodingJob


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture
def enqueue(database: InMemoryDatabase, queue: FakeQueue) -> EnqueueTranscoding:
    return EnqueueTranscoding(lambda: InMemoryUnitOfWork(database), queue, lambda: NOW)


async def test_a_new_video_gets_a_job_that_is_put_in_the_queue_once(
    enqueue: EnqueueTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id = uuid7()

    await enqueue(video_id, RAW)

    job = database.jobs[video_id]
    assert (job.source, job.status, job.created_at, job.enqueued_at) == (RAW, JobStatus.QUEUED, NOW, NOW)
    assert queue.messages == [video_id]


async def test_the_same_event_again_makes_no_second_job_and_no_second_message(
    enqueue: EnqueueTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id = uuid7()
    await enqueue(video_id, RAW)

    await enqueue(video_id, RAW)  # Kafka delivers at least once

    assert list(database.jobs) == [video_id]
    assert queue.messages == [video_id]


async def test_when_the_queue_is_down_the_job_is_kept_and_the_next_delivery_puts_it_in_the_queue(
    enqueue: EnqueueTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id = uuid7()
    queue.down = True
    with pytest.raises(QueueUnavailable):
        await enqueue(video_id, RAW)  # the consumer stops, and the event is delivered again
    assert database.jobs[video_id].enqueued_at is None
    assert queue.messages == []
    queue.down = False

    await enqueue(video_id, RAW)

    assert database.jobs[video_id].enqueued_at == NOW
    assert queue.messages == [video_id]


async def test_when_the_service_stopped_after_the_queue_took_the_job_the_next_delivery_may_put_it_there_again(
    database: InMemoryDatabase, queue: FakeQueue
):
    # The queue and the database are two places: nothing makes them one transaction. The second message is harmless,
    # because a worker skips a job that is already taken (E5-S2); the message that is lost would not be.
    video_id = uuid7()
    units_of_work = iter([False, True, False, False])  # the job is saved, the mark that it is in the queue is not
    stopping = EnqueueTranscoding(
        lambda: InMemoryUnitOfWork(database, commit_fails=next(units_of_work)), queue, lambda: NOW
    )
    with pytest.raises(ConnectionError):
        await stopping(video_id, RAW)
    assert queue.messages == [video_id]

    await EnqueueTranscoding(lambda: InMemoryUnitOfWork(database), queue, lambda: NOW)(video_id, RAW)

    assert queue.messages == [video_id, video_id]
    assert database.jobs[video_id].enqueued_at == NOW


async def test_a_job_that_a_worker_has_taken_is_not_put_in_the_queue_again(
    enqueue: EnqueueTranscoding, database: InMemoryDatabase, queue: FakeQueue
):
    video_id: UUID = uuid7()
    database.jobs[video_id] = processing(TranscodingJob.new(video_id, RAW, NOW - timedelta(minutes=5)))

    await enqueue(video_id, RAW)

    assert queue.messages == []
    assert database.jobs[video_id].status == JobStatus.PROCESSING
