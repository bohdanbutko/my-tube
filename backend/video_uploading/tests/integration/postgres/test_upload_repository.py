import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from db_helpers import rows
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from video_uploading.adapters.outbound.postgres.tables import uploads
from video_uploading.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_uploading.domain.details import Description, Title
from video_uploading.domain.upload import Upload, UploadStatus

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 21, 12, 0, 0, 123456, tzinfo=UTC)


def an_upload() -> Upload:
    return Upload(
        id=uuid7(),
        author_id=uuid7(),
        title=Title("Cats on a roof"),
        description=Description("Two cats, one roof"),
        content_type="video/mp4",
        size=40 * 1024 * 1024 * 1024,  # more than a 32-bit integer holds
        part_size=16 * 1024 * 1024,
        storage_upload_id="storage-upload-1",
        status=UploadStatus.STARTED,
        created_at=NOW,
    )


async def test_an_added_upload_is_found_by_the_id_of_the_video_with_all_it_had(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.uploads.find(upload.id) == upload


async def test_an_unknown_video_is_not_found(unit_of_work: Callable[[], PostgresUnitOfWork]):
    async with unit_of_work() as uow:
        assert await uow.uploads.find(uuid7()) is None


async def test_leaving_without_a_commit_saves_nothing(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine: AsyncEngine
):
    async with unit_of_work() as uow:
        await uow.uploads.add(an_upload())

    assert await rows(engine, uploads) == []


async def test_a_confirmed_upload_is_saved_with_its_new_status(unit_of_work: Callable[[], PostgresUnitOfWork]):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.uploads.update(upload.confirm())
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.uploads.find(upload.id) == upload.confirm()


async def test_an_upload_that_is_locked_makes_the_next_one_who_asks_for_it_wait(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    async with unit_of_work() as first, unit_of_work() as second:
        await first.uploads.find(upload.id, lock=True)
        waiting = asyncio.create_task(second.uploads.find(upload.id, lock=True))
        await asyncio.sleep(0.5)
        assert not waiting.done()  # it waits for the first transaction to end
        await first.commit()
        assert (await asyncio.wait_for(waiting, timeout=5)) == upload


async def test_only_the_uploads_that_were_started_before_the_moment_and_not_confirmed_are_deleted(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    old, confirmed, recent = an_upload(), an_upload(), an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(old)
        await uow.uploads.add(confirmed)
        await uow.uploads.add(replace(recent, created_at=NOW + timedelta(days=1)))
        await uow.uploads.update(confirmed.confirm())
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.uploads.delete_unfinished_before(NOW + timedelta(hours=1)) == 1
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.uploads.find(old.id) is None
        assert await uow.uploads.find(confirmed.id) is not None
        assert await uow.uploads.find(recent.id) is not None


async def test_the_requests_to_process_again_and_the_time_of_the_last_are_kept(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    upload = an_upload().confirm()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    asked = upload.retry_requested(NOW, timedelta(days=1))
    async with unit_of_work() as uow:
        await uow.uploads.update(asked)
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.uploads.find(upload.id)
        assert found is not None
        assert (found.retry_requests, found.last_retry_requested_at) == (1, NOW)


async def test_a_cancelled_upload_is_saved_with_its_status_and_is_forgotten_like_one_that_was_abandoned(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.uploads.update(upload.cancel())
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.uploads.find(upload.id)
        assert found is not None and found.status == UploadStatus.CANCELLED
        assert await uow.uploads.delete_unfinished_before(NOW + timedelta(hours=1)) == 1


async def test_the_uploads_of_an_author_are_found_by_an_index(engine: AsyncEngine):
    """The quota counts the uploads of the author at every start."""
    async with engine.connect() as connection:
        found = await connection.execute(
            text("SELECT indexdef FROM pg_indexes WHERE tablename = 'uploads' AND indexdef LIKE :columns"),
            {"columns": "%(author_id, created_at)%"},
        )

    assert found.first() is not None
