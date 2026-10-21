from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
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
