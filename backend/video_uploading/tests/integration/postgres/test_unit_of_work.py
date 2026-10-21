from collections.abc import Callable

import pytest
from db_helpers import rows
from rustfs import BUCKET
from sqlalchemy.ext.asyncio import AsyncEngine
from test_upload_repository import an_upload

from video_uploading.adapters.outbound.postgres.tables import outbox, uploads
from video_uploading.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_uploading.domain.events import VideoUploaded

pytestmark = pytest.mark.integration


async def test_confirming_saves_the_status_and_the_event_in_one_commit(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.uploads.update(upload.confirm())
        uow.events.add(VideoUploaded.of(upload))
        await uow.commit()

    (row,) = await rows(engine, uploads)
    assert row["status"] == "confirmed"
    (event,) = await rows(engine, outbox)
    assert (event["topic"], event["type"], event["source"], event["key"]) == (
        "video-uploads",
        "mytube.video_uploading.VideoUploaded",
        "video_uploading",
        str(upload.id),
    )
    assert event["payload"] == {
        "video_id": str(upload.id),
        "author_id": str(upload.author_id),
        "title": "Cats on a roof",
        "description": "Two cats, one roof",
        "content_type": "video/mp4",
        "size": upload.size,
        "bucket": BUCKET,
        "object_key": f"{upload.id}/source",
    }
    assert event["published_at"] is None


async def test_leaving_without_a_commit_saves_neither_the_status_nor_the_event(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    upload = an_upload()
    async with unit_of_work() as uow:
        await uow.uploads.add(upload)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.uploads.update(upload.confirm())
        uow.events.add(VideoUploaded.of(upload))

    (row,) = await rows(engine, uploads)
    assert row["status"] == "started"
    assert await rows(engine, outbox) == []
