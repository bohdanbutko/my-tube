from datetime import timedelta
from uuid import uuid7

from in_memory import NOW, RAW

from video_processing.domain.job import JobStatus, TranscodingJob


def test_a_new_job_waits_in_the_queue_and_has_not_been_put_there_yet():
    video_id = uuid7()

    job = TranscodingJob.new(video_id, RAW, NOW)

    assert (job.video_id, job.source, job.status, job.created_at, job.enqueued_at) == (
        video_id,
        RAW,
        JobStatus.QUEUED,
        NOW,
        None,
    )


def test_a_job_that_was_put_in_the_queue_remembers_when():
    job = TranscodingJob.new(uuid7(), RAW, NOW)

    enqueued = job.enqueued(NOW + timedelta(seconds=1))

    assert enqueued.enqueued_at == NOW + timedelta(seconds=1)
    assert job.enqueued_at is None  # a job is a value: the old one is as it was
