from dataclasses import replace
from datetime import timedelta
from uuid import uuid7

import pytest
from in_memory import NOW, RAW

from video_processing.domain.errors import InvalidTransition
from video_processing.domain.events import FailureReason
from video_processing.domain.job import JobStatus, TranscodingJob


def queued() -> TranscodingJob:
    return TranscodingJob.new(uuid7(), RAW, NOW)


def processing() -> TranscodingJob:
    return queued().start(NOW + timedelta(seconds=1))


def test_a_job_that_is_taken_is_being_processed_since_then():
    job = queued().start(NOW + timedelta(seconds=1))

    assert (job.status, job.started_at) == (JobStatus.PROCESSING, NOW + timedelta(seconds=1))


def test_a_job_that_is_done_is_ready_and_remembers_when():
    job = processing().finish(NOW + timedelta(minutes=1))

    assert (job.status, job.finished_at, job.failure_reason) == (JobStatus.READY, NOW + timedelta(minutes=1), None)


def test_a_job_that_cannot_be_done_is_failed_and_remembers_why():
    job = processing().fail(FailureReason.NOT_A_VIDEO, NOW + timedelta(minutes=1))

    assert (job.status, job.finished_at, job.failure_reason) == (
        JobStatus.FAILED,
        NOW + timedelta(minutes=1),
        "not_a_video",
    )


def test_a_job_that_is_given_back_waits_in_the_queue_again():
    job = processing().release()

    assert (job.status, job.started_at) == (JobStatus.QUEUED, None)


def test_a_job_that_is_given_back_because_the_worker_stops_does_not_count_an_attempt():
    assert processing().release().attempts == 0


def test_a_worker_that_takes_over_a_job_of_a_dead_one_starts_it_anew_and_counts_the_attempt_that_died():
    job = processing().take_over(NOW + timedelta(hours=1), max_attempts=3)

    assert (job.status, job.started_at, job.attempts) == (JobStatus.PROCESSING, NOW + timedelta(hours=1), 1)


def test_a_failed_attempt_is_counted_and_the_job_waits_for_the_next_one():
    job = processing().attempt_failed(NOW, max_attempts=3)

    assert (job.status, job.started_at, job.attempts) == (JobStatus.QUEUED, None, 1)


@pytest.mark.parametrize("how", ["attempt_failed", "take_over"])
def test_the_attempt_that_reaches_the_limit_fails_the_job_for_good(how: str):
    job = replace(processing(), attempts=2)

    over = getattr(job, how)(NOW + timedelta(minutes=5), max_attempts=3)

    assert (over.status, over.failure_reason, over.attempts, over.finished_at) == (
        JobStatus.FAILED,
        "retries_exhausted",
        3,
        NOW + timedelta(minutes=5),
    )


@pytest.mark.parametrize(
    ("action", "from_job"),
    [
        ("start", processing()),  # taken already
        ("take_over", queued()),  # nobody has it
        ("attempt_failed", queued()),
        ("finish", queued()),  # never started
        ("fail", queued()),
        ("release", queued()),
    ],
    ids=["start-taken", "take-over-queued", "attempt-failed-queued", "finish-queued", "fail-queued", "release-queued"],
)
def test_a_job_cannot_make_a_move_that_its_state_does_not_allow(action: str, from_job: TranscodingJob):
    arguments = {
        "start": (NOW,),
        "take_over": (NOW, 3),
        "attempt_failed": (NOW, 3),
        "finish": (NOW,),
        "fail": (FailureReason.NOT_A_VIDEO, NOW),
        "release": (),
    }[action]

    with pytest.raises(InvalidTransition):
        getattr(from_job, action)(*arguments)


@pytest.mark.parametrize("final", ["ready", "failed"])
def test_a_job_that_is_over_stays_over(final: str):
    job = processing().finish(NOW) if final == "ready" else processing().fail(FailureReason.NOT_A_VIDEO, NOW)

    moves = (
        lambda: job.start(NOW),
        lambda: job.take_over(NOW, 3),
        lambda: job.attempt_failed(NOW, 3),
        lambda: job.finish(NOW),
        lambda: job.release(),
    )
    for move in moves:
        with pytest.raises(InvalidTransition):
            move()
