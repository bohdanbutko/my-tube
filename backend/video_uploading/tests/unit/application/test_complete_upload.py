from uuid import uuid7

import pytest
from in_memory import FakeStorage, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.complete_upload import CompleteUpload
from video_uploading.application.errors import StorageUnavailable, UploadIncomplete, UploadNotFound
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.ports import UploadedPart
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.events import VideoUploaded
from video_uploading.domain.upload import UploadStatus

AUTHOR = uuid7()
FULL = [
    UploadedPart(number=1, size=16 * MiB, etag="e1"),
    UploadedPart(number=2, size=16 * MiB, etag="e2"),
    UploadedPart(number=3, size=8 * MiB, etag="e3"),
]  # the parts of a file of 40 MiB


@pytest.fixture
def complete_upload(database: InMemoryDatabase, storage: FakeStorage) -> CompleteUpload:
    return CompleteUpload(lambda: InMemoryUnitOfWork(database), storage)


@pytest.fixture
async def video_id(start_upload: StartUpload):
    return (await start_upload(AUTHOR, "Cats", "Two cats", "video/mp4", 40 * MiB)).video_id


async def test_a_complete_upload_is_finished_in_the_storage_and_confirmed_with_one_event(
    complete_upload: CompleteUpload, database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.uploaded = FULL

    await complete_upload(AUTHOR, video_id)

    assert database.uploads[video_id].status == UploadStatus.CONFIRMED
    assert storage.completed_with == [FULL]  # with the etags the storage itself listed
    (event,) = database.events
    assert event == VideoUploaded(
        video_id=video_id,
        author_id=AUTHOR,
        title="Cats",
        description="Two cats",
        content_type="video/mp4",
        size=40 * MiB,
        object_key=f"{video_id}/source",
    )


async def test_parts_that_are_missing_are_named_and_nothing_is_finished_or_published(
    complete_upload: CompleteUpload, database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.uploaded = [FULL[0], FULL[2]]  # the second part never arrived

    with pytest.raises(UploadIncomplete) as error:
        await complete_upload(AUTHOR, video_id)

    assert error.value.missing == [2]
    assert database.uploads[video_id].status == UploadStatus.STARTED
    assert storage.completed_with == []
    assert database.events == []


async def test_a_part_of_another_length_than_it_should_be_counts_as_missing(
    complete_upload: CompleteUpload, storage: FakeStorage, video_id
):
    storage.uploaded = [FULL[0], UploadedPart(number=2, size=100, etag="e2"), FULL[2]]

    with pytest.raises(UploadIncomplete) as error:
        await complete_upload(AUTHOR, video_id)

    assert error.value.missing == [2]


async def test_an_upload_without_any_part_is_incomplete(complete_upload: CompleteUpload, video_id):
    with pytest.raises(UploadIncomplete) as error:
        await complete_upload(AUTHOR, video_id)

    assert error.value.missing == [1, 2, 3]


async def test_confirming_again_changes_nothing_and_publishes_nothing(
    complete_upload: CompleteUpload, database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.uploaded = FULL
    await complete_upload(AUTHOR, video_id)

    storage.down = True  # an upload that is confirmed is answered from the database, the storage is not asked

    await complete_upload(AUTHOR, video_id)  # the client did not get the answer and asks again

    assert len(database.events) == 1
    assert len(storage.completed_with) == 1


async def test_somebody_elses_upload_and_an_unknown_one_look_the_same(complete_upload: CompleteUpload, video_id):
    with pytest.raises(UploadNotFound):
        await complete_upload(uuid7(), video_id)
    with pytest.raises(UploadNotFound):
        await complete_upload(AUTHOR, uuid7())


async def test_when_the_database_failed_after_the_storage_was_finished_the_next_try_confirms_it(
    database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.uploaded = FULL
    units_of_work = iter([False, True, False])  # the read, the confirmation that fails, then everything works
    failing_once = CompleteUpload(lambda: InMemoryUnitOfWork(database, commit_fails=next(units_of_work)), storage)
    with pytest.raises(ConnectionError):
        await failing_once(AUTHOR, video_id)
    assert database.uploads[video_id].status == UploadStatus.STARTED
    assert len(storage.objects) == 1  # the object is whole in the storage; its upload no longer is

    await CompleteUpload(lambda: InMemoryUnitOfWork(database), storage)(AUTHOR, video_id)

    assert database.uploads[video_id].status == UploadStatus.CONFIRMED
    assert len(database.events) == 1
    assert len(storage.completed_with) == 1  # not finished a second time


async def test_an_upload_the_storage_forgot_without_an_object_to_show_for_it_is_not_found(
    complete_upload: CompleteUpload, storage: FakeStorage, video_id
):
    storage.objects[f"{video_id}/source"] = 1  # something is there, but of another size than the upload declared

    with pytest.raises(UploadNotFound):
        await complete_upload(AUTHOR, video_id)


async def test_when_the_storage_is_down_nothing_is_confirmed(
    complete_upload: CompleteUpload, database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.down = True

    with pytest.raises(StorageUnavailable):
        await complete_upload(AUTHOR, video_id)

    assert database.uploads[video_id].status == UploadStatus.STARTED


async def test_the_progress_of_a_confirmed_upload_needs_no_storage_and_has_every_part(
    complete_upload: CompleteUpload, storage: FakeStorage, database: InMemoryDatabase, video_id
):
    storage.uploaded = FULL
    await complete_upload(AUTHOR, video_id)
    storage.down = True  # the storage no longer has the upload; it is not asked

    progress = await GetUpload(lambda: InMemoryUnitOfWork(database), storage)(AUTHOR, video_id)

    assert progress.status == UploadStatus.CONFIRMED
    assert [(part.number, part.size) for part in progress.uploaded] == [(1, 16 * MiB), (2, 16 * MiB), (3, 8 * MiB)]


async def test_a_call_that_confirms_while_another_one_does_not_publish_a_second_event(
    database: InMemoryDatabase, storage: FakeStorage, video_id
):
    storage.uploaded = FULL
    complete = CompleteUpload(lambda: InMemoryUnitOfWork(database), storage)
    complete_in_storage = storage.complete_multipart_upload

    async def a_second_call_gets_ahead(key, storage_upload_id, parts):
        await complete_in_storage(key, storage_upload_id, parts)
        await complete(AUTHOR, video_id)  # at this moment the other call finishes and confirms the upload

    storage.complete_multipart_upload = a_second_call_gets_ahead  # ty: ignore[invalid-assignment]

    await complete(AUTHOR, video_id)

    assert len(database.events) == 1
