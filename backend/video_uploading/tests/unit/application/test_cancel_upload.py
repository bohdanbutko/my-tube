from uuid import uuid7

import pytest
from in_memory import FakeStorage, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.errors import StorageUnavailable, UploadAlreadySent, UploadNotFound
from video_uploading.application.start_upload import StartUpload

AUTHOR = uuid7()


@pytest.fixture
def cancel_upload(database: InMemoryDatabase, storage: FakeStorage) -> CancelUpload:
    return CancelUpload(lambda: InMemoryUnitOfWork(database), storage)


async def a_started_upload(start_upload: StartUpload):
    return (await start_upload(AUTHOR, "Cats", "Two cats", "video/mp4", 40 * MiB)).video_id


async def test_the_author_cancels_an_upload_that_is_not_sent_and_the_storage_drops_its_parts(
    cancel_upload: CancelUpload, start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    video_id = await a_started_upload(start_upload)

    await cancel_upload(AUTHOR, video_id)

    assert storage.aborted == [(f"{video_id}/source", "storage-upload-1")]
    assert video_id not in database.uploads  # it no longer counts against the quota


@pytest.mark.parametrize("who", ["somebody-else", "no-such-video"])
async def test_nothing_is_cancelled_for_an_upload_that_is_not_the_authors_or_not_there(
    cancel_upload: CancelUpload,
    start_upload: StartUpload,
    database: InMemoryDatabase,
    storage: FakeStorage,
    who: str,
):
    video_id = await a_started_upload(start_upload)

    with pytest.raises(UploadNotFound):
        if who == "somebody-else":
            await cancel_upload(uuid7(), video_id)
        else:
            await cancel_upload(AUTHOR, uuid7())

    assert storage.aborted == []
    assert video_id in database.uploads


async def test_an_upload_that_was_sent_is_not_cancelled(
    cancel_upload: CancelUpload, start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    video_id = await a_started_upload(start_upload)
    database.uploads[video_id] = database.uploads[video_id].confirm()

    with pytest.raises(UploadAlreadySent):
        await cancel_upload(AUTHOR, video_id)

    assert storage.aborted == []
    assert video_id in database.uploads


async def test_an_upload_the_storage_has_forgotten_is_cancelled_all_the_same(
    cancel_upload: CancelUpload, start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    video_id = await a_started_upload(start_upload)
    storage.forgotten = True  # aborted before, or dropped by the rule of the bucket

    await cancel_upload(AUTHOR, video_id)

    assert video_id not in database.uploads


async def test_when_the_storage_is_down_nothing_is_cancelled_and_the_author_can_try_again(
    cancel_upload: CancelUpload, start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    video_id = await a_started_upload(start_upload)
    storage.down = True

    with pytest.raises(StorageUnavailable):
        await cancel_upload(AUTHOR, video_id)

    assert video_id in database.uploads
