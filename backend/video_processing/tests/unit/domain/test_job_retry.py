from dataclasses import replace
from uuid import uuid7

import pytest
from in_memory import NOW, RAW

from video_processing.domain.errors import InvalidTransition
from video_processing.domain.events import FailureReason
from video_processing.domain.job import JobStatus, TranscodingJob


def failed(reason: FailureReason) -> TranscodingJob:
    job = TranscodingJob.new(uuid7(), RAW, NOW).enqueued(NOW).start(NOW)
    return job.fail(reason, NOW)


@pytest.mark.parametrize("reason", [FailureReason.TRANSCODING_FAILED, FailureReason.RETRIES_EXHAUSTED])
def test_a_failed_job_that_can_be_helped_is_queued_again_with_a_clean_slate(reason: FailureReason):
    job = replace(failed(reason), attempts=3)

    again = job.retry()

    assert (again.status, again.attempts, again.failure_reason, again.finished_at) == (JobStatus.QUEUED, 0, None, None)
    assert (again.started_at, again.enqueued_at) == (None, None)  # not yet taken, not yet in the queue
    assert (again.video_id, again.source, again.created_at) == (job.video_id, job.source, job.created_at)


@pytest.mark.parametrize("reason", [FailureReason.NOT_A_VIDEO, FailureReason.TOO_LONG, FailureReason.SOURCE_MISSING])
def test_a_job_that_failed_because_of_the_file_cannot_be_done_again(reason: FailureReason):
    with pytest.raises(InvalidTransition):
        failed(reason).retry()


@pytest.mark.parametrize("status", ["queued", "processing", "ready"])
def test_a_job_that_did_not_fail_cannot_be_retried(status: str):
    job = TranscodingJob.new(uuid7(), RAW, NOW)
    if status != "queued":
        job = job.start(NOW)
    if status == "ready":
        job = job.finish(NOW)

    with pytest.raises(InvalidTransition):
        job.retry()
