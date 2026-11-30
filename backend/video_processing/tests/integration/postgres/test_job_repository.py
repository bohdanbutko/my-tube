import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from db_helpers import rows
from in_memory import RAW
from sqlalchemy.ext.asyncio import AsyncEngine

from video_processing.adapters.outbound.postgres.tables import processing_jobs
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.domain.events import FailureReason
from video_processing.domain.job import JobStatus, TranscodingJob

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 25, 12, 0, 0, 123456, tzinfo=UTC)


def a_job() -> TranscodingJob:
    return TranscodingJob.new(uuid7(), replace(RAW, size=40 * 1024 * 1024 * 1024), NOW)  # more than 32 bits


async def test_an_added_job_comes_back_with_all_it_had(unit_of_work: Callable[[], PostgresUnitOfWork]):
    job = a_job()
    async with unit_of_work() as uow:
        assert await uow.jobs.add_if_absent(job) == job
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.jobs.add_if_absent(job) == job  # found, not added again


async def test_a_second_job_for_the_same_video_is_not_made_and_the_first_one_is_given_back(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine: AsyncEngine
):
    first = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(first)
        await uow.commit()
    other_file = replace(first, source=replace(RAW, key="another/source"), created_at=NOW + timedelta(hours=1))

    async with unit_of_work() as uow:
        assert await uow.jobs.add_if_absent(other_file) == first
        await uow.commit()

    assert len(await rows(engine, processing_jobs)) == 1


async def test_two_events_at_the_same_moment_make_one_job(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine: AsyncEngine
):
    job = a_job()

    async def add() -> TranscodingJob:
        async with unit_of_work() as uow:
            added = await uow.jobs.add_if_absent(job)
            await uow.commit()
            return added

    results = await asyncio.gather(*(add() for _ in range(10)))

    assert results == [job] * 10
    assert len(await rows(engine, processing_jobs)) == 1


async def test_the_time_the_queue_took_the_job_is_written_down_once(unit_of_work: Callable[[], PostgresUnitOfWork]):
    job = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.jobs.mark_enqueued(job.video_id, NOW + timedelta(seconds=1))
        await uow.commit()
    async with unit_of_work() as uow:
        await uow.jobs.mark_enqueued(job.video_id, NOW + timedelta(seconds=99))  # the second time changes nothing
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.jobs.add_if_absent(job)
    assert (found.status, found.enqueued_at) == (JobStatus.QUEUED, NOW + timedelta(seconds=1))


async def test_the_jobs_that_have_been_queued_for_long_are_found_oldest_first_and_a_requeued_one_is_not_found_again(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    stale, never_queued, recent, taken = a_job(), a_job(), a_job(), a_job()
    async with unit_of_work() as uow:
        for job in (stale.enqueued(NOW), never_queued, recent.enqueued(NOW + timedelta(hours=2)), taken.enqueued(NOW)):
            await uow.jobs.add_if_absent(job)
        await uow.jobs.update(taken.start(NOW))
        await uow.commit()

    async with unit_of_work() as uow:
        before = await uow.jobs.queued_before(NOW + timedelta(hours=1), limit=10)
        await uow.jobs.mark_requeued(stale.video_id, NOW + timedelta(hours=1))
        await uow.commit()
    async with unit_of_work() as uow:
        after = await uow.jobs.queued_before(NOW + timedelta(hours=1), limit=10)

    assert set(before) == {stale.video_id, never_queued.video_id}
    assert after == [never_queued.video_id]


async def test_leaving_without_a_commit_saves_nothing(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine: AsyncEngine
):
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(a_job())

    assert await rows(engine, processing_jobs) == []


async def test_a_job_that_changed_is_saved_with_all_its_new_state(unit_of_work: Callable[[], PostgresUnitOfWork]):
    job = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.commit()
    started = job.start(NOW + timedelta(seconds=5))
    retried = started.attempt_failed(NOW + timedelta(seconds=7), max_attempts=3)  # an attempt is counted
    failed = started.fail(FailureReason.NOT_A_VIDEO, NOW + timedelta(seconds=9))

    for state in (started, retried, failed):
        async with unit_of_work() as uow:
            await uow.jobs.update(state)
            await uow.commit()
        async with unit_of_work() as uow:
            assert await uow.jobs.find(job.video_id) == state


async def test_a_job_nobody_made_is_not_found(unit_of_work: Callable[[], PostgresUnitOfWork]):
    async with unit_of_work() as uow:
        assert await uow.jobs.find(uuid7()) is None


async def test_a_job_that_is_locked_makes_the_next_one_who_asks_for_it_wait(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    job = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.commit()

    async with unit_of_work() as first, unit_of_work() as second:
        await first.jobs.find(job.video_id, lock=True)
        waiting = asyncio.create_task(second.jobs.find(job.video_id, lock=True))
        await asyncio.sleep(0.5)
        assert not waiting.done()  # two workers cannot take the same job
        await first.commit()
        assert (await asyncio.wait_for(waiting, timeout=5)) == job


async def test_a_job_that_goes_back_to_the_queue_forgets_when_the_queue_took_it_before(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    job = a_job().enqueued(NOW)
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.jobs.update(job.start(NOW).fail(FailureReason.RETRIES_EXHAUSTED, NOW))
        await uow.commit()

    async with unit_of_work() as uow:
        failed = await uow.jobs.find(job.video_id, lock=True)
        assert failed is not None
        await uow.jobs.update(failed.retry())
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.jobs.find(job.video_id)
    assert found is not None
    assert (found.status, found.enqueued_at, found.failure_reason, found.attempts) == (JobStatus.QUEUED, None, None, 0)
