import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
from in_memory import FakeStorage, MiB
from sqlalchemy.ext.asyncio import AsyncEngine

from video_uploading.adapters.outbound.postgres.tables import outbox
from video_uploading.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.complete_upload import CompleteUpload
from video_uploading.application.errors import UploadAlreadySent
from video_uploading.application.ports import UploadedPart
from video_uploading.domain.details import Description, Title
from video_uploading.domain.upload import Upload, UploadStatus

pytestmark = pytest.mark.integration

AUTHOR = uuid7()


async def a_started_upload(unit_of_work: Callable[[], PostgresUnitOfWork]) -> Upload:
    upload = Upload(
        id=uuid7(),
        author_id=AUTHOR,
        title=Title("Cats"),
        description=Description(""),
        content_type="video/mp4",
        size=10 * MiB,
        part_size=10 * MiB,
        storage_upload_id="storage-upload-1",
        status=UploadStatus.STARTED,
        created_at=datetime(2026, 12, 10, tzinfo=UTC),
    )
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()
    return upload


async def test_a_cancellation_while_the_upload_is_being_finished_waits_for_it_and_finds_it_sent(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    """Otherwise the record could be gone when the finishing is done: the author is told it was sent, nobody gets the
    event, and the whole file stays in the storage."""
    upload = await a_started_upload(unit_of_work)
    storage = FakeStorage()
    storage.uploaded = [UploadedPart(1, 10 * MiB, "etag-1")]
    storage.entered, storage.hold = asyncio.Event(), asyncio.Event()

    completing = asyncio.create_task(CompleteUpload(unit_of_work, storage)(AUTHOR, upload.id))
    await storage.entered.wait()  # the storage is finishing the upload
    cancelling = asyncio.create_task(CancelUpload(unit_of_work, storage)(AUTHOR, upload.id))
    done, _ = await asyncio.wait({cancelling}, timeout=0.5)
    assert not done  # it waits for the confirmation instead of racing it
    storage.hold.set()
    await completing

    with pytest.raises(UploadAlreadySent):
        await cancelling
    assert storage.aborted == []
    async with unit_of_work() as uow:
        found = await uow.uploads.find(upload.id)
        assert found is not None and found.status == UploadStatus.CONFIRMED


async def test_two_confirmations_at_the_same_moment_finish_the_upload_once_and_tell_the_others_once(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine: AsyncEngine
):
    upload = await a_started_upload(unit_of_work)
    storage = FakeStorage()
    storage.uploaded = [UploadedPart(1, 10 * MiB, "etag-1")]
    storage.entered, storage.hold = asyncio.Event(), asyncio.Event()
    complete = CompleteUpload(unit_of_work, storage)

    first = asyncio.create_task(complete(AUTHOR, upload.id))
    await storage.entered.wait()
    second = asyncio.create_task(complete(AUTHOR, upload.id))
    await asyncio.sleep(0.3)  # the second one is waiting for the lock, not finishing the upload as well
    storage.hold.set()
    await asyncio.gather(first, second)

    assert len(storage.completed_with) == 1
    assert len(await rows(engine, outbox)) == 1
