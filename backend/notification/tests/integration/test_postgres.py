from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from notification.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from notification.domain.video_record import Outcome, VideoRecord

pytestmark = pytest.mark.integration

AUTHOR = uuid7()


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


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


async def test_delete_before_removes_the_old_entries_of_every_user_and_keeps_the_new_ones(
    unit_of_work, engine: AsyncEngine
):
    async with unit_of_work() as work:
        for title in ("old", "new"):
            await work.inbox.add(AUTHOR, uuid7(), "video_ready", title, None)
        await work.commit()
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE notifications SET created_at = now() - interval '40 days' WHERE title = 'old'")
        )

    async with unit_of_work() as work:
        deleted = await work.inbox.delete_before(datetime.now(UTC) - timedelta(days=30))
        await work.commit()

    async with unit_of_work() as work:
        remaining = [entry.title for entry in await work.inbox.after(AUTHOR, 0, 10)]
    assert (deleted, remaining) == (1, ["new"])
