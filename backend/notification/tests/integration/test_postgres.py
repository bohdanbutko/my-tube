from collections.abc import Callable
from uuid import uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from notification.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from notification.domain.video_record import Outcome, VideoRecord

pytestmark = pytest.mark.integration

AUTHOR = uuid7()


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


async def test_an_address_is_found_and_a_new_one_for_the_same_user_replaces_it(unit_of_work):
    async with unit_of_work() as work:
        assert await work.emails.find(AUTHOR) is None
        await work.emails.remember(AUTHOR, "old@example.com")
        await work.emails.remember(AUTHOR, "new@example.com")
        await work.commit()

    async with unit_of_work() as work:
        assert await work.emails.find(AUTHOR) == "new@example.com"


async def test_a_video_nobody_has_mentioned_is_new_and_what_is_saved_comes_back(unit_of_work):
    video_id = uuid7()
    async with unit_of_work() as work:
        assert await work.videos.get(video_id) == VideoRecord(video_id)
        await work.videos.save(VideoRecord(video_id).with_upload(AUTHOR, "Cats").with_failure("too_long", "5 hours"))
        await work.commit()

    async with unit_of_work() as work:
        record = await work.videos.get(video_id)

    assert (record.author_id, record.title, record.outcome, record.failure_reason, record.emailed) == (
        AUTHOR,
        "Cats",
        Outcome.FAILED,
        "too_long",
        None,
    )


async def test_leaving_without_a_commit_saves_nothing(unit_of_work):
    video_id = uuid7()
    async with unit_of_work() as work:
        await work.videos.save(VideoRecord(video_id).with_upload(AUTHOR, "Cats"))

    async with unit_of_work() as work:
        assert await work.videos.get(video_id) == VideoRecord(video_id)


async def test_the_videos_waiting_for_an_author_are_those_with_a_result_that_was_not_told(unit_of_work):
    waiting, told, no_result, somebody_elses = uuid7(), uuid7(), uuid7(), uuid7()
    async with unit_of_work() as work:
        await work.videos.save(VideoRecord(waiting).with_upload(AUTHOR, "A").with_ready())
        await work.videos.save(VideoRecord(told).with_upload(AUTHOR, "B").with_ready().with_email_sent())
        await work.videos.save(VideoRecord(no_result).with_upload(AUTHOR, "C"))
        await work.videos.save(VideoRecord(somebody_elses).with_upload(uuid7(), "D").with_ready())
        await work.commit()

    async with unit_of_work() as work:
        assert await work.videos.waiting_for(AUTHOR) == [waiting]
