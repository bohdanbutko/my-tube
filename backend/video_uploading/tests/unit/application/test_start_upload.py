from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import uuid7

import pytest
from in_memory import LIMITS, NOW, FakeStorage, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.errors import QuotaExceeded, StorageUnavailable
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.errors import InvalidUpload
from video_uploading.domain.upload import MAX_PARTS, UploadStatus

AUTHOR = uuid7()


async def start(
    start_upload: StartUpload,
    title: str = "  Cats on a roof ",
    description: str = "",
    content_type: str = "video/mp4",
    size: int = 40 * MiB,
):
    return await start_upload(AUTHOR, title, description, content_type, size)


async def test_an_upload_is_stored_with_the_part_size_the_service_chose_and_the_id_of_the_storage_upload(
    start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    started = await start(start_upload)

    upload = database.uploads[started.video_id]
    assert (started.part_size, started.parts_count) == (16 * MiB, 3)
    assert upload.author_id == AUTHOR
    assert upload.title.value == "Cats on a roof"
    assert (upload.size, upload.part_size, upload.status, upload.created_at) == (
        40 * MiB,
        16 * MiB,
        UploadStatus.STARTED,
        NOW,
    )
    assert upload.storage_upload_id == "storage-upload-1"
    assert storage.started == [(f"{started.video_id}/source", "video/mp4")]


async def test_a_file_that_needs_too_many_parts_gets_larger_ones(database: InMemoryDatabase, storage: FakeStorage):
    size = MAX_PARTS * 16 * MiB + 1  # one byte over what 16 MiB parts can hold
    unlimited = StartUpload(
        lambda: InMemoryUnitOfWork(database), storage, lambda: NOW, replace(LIMITS, max_size=2 * size)
    )

    started = await start(unlimited, size=size)

    assert started.part_size > 16 * MiB
    assert started.parts_count <= MAX_PARTS


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"title": "   "}, "title"),
        ({"description": "x" * 5001}, "description"),
        ({"content_type": "text/html"}, "content_type"),
        ({"size": 0}, "size"),
        ({"size": LIMITS.max_size + 1}, "size"),
    ],
)
async def test_input_that_is_not_acceptable_names_the_field_and_changes_nothing(
    start_upload: StartUpload,
    database: InMemoryDatabase,
    storage: FakeStorage,
    changes: dict[str, Any],
    field: str,
):
    with pytest.raises(InvalidUpload) as error:
        await start(start_upload, **changes)

    assert error.value.field == field
    assert database.uploads == {}
    assert storage.started == []


async def test_the_largest_allowed_file_is_accepted(start_upload: StartUpload):
    started = await start(start_upload, size=LIMITS.max_size)

    assert started.parts_count == LIMITS.max_size // (16 * MiB)


async def test_when_the_storage_is_down_nothing_is_stored(
    start_upload: StartUpload, database: InMemoryDatabase, storage: FakeStorage
):
    storage.down = True

    with pytest.raises(StorageUnavailable):
        await start(start_upload)

    assert database.uploads == {}


async def test_an_author_cannot_have_more_uploads_open_than_the_limit_but_can_start_another_once_one_is_sent(
    start_upload: StartUpload, database: InMemoryDatabase
):
    for _ in range(LIMITS.max_open_uploads):
        await start(start_upload)

    with pytest.raises(QuotaExceeded):
        await start(start_upload)

    first = next(iter(database.uploads.values()))
    database.uploads[first.id] = first.confirm()
    await start(start_upload)  # one was sent: it is not open any more


async def test_an_author_cannot_start_more_uploads_in_a_day_than_the_limit_and_the_day_goes_on_as_time_does(
    database: InMemoryDatabase, storage: FakeStorage
):
    clock = [NOW]
    start_upload = StartUpload(lambda: InMemoryUnitOfWork(database), storage, lambda: clock[0], LIMITS)
    for _ in range(LIMITS.max_uploads_per_day):
        started = await start(start_upload)
        database.uploads[started.video_id] = database.uploads[started.video_id].confirm()  # none is left open

    with pytest.raises(QuotaExceeded):
        await start(start_upload)
    assert len(storage.started) == LIMITS.max_uploads_per_day  # nothing was started in the storage for the refused one

    clock[0] = NOW + timedelta(days=1, seconds=1)
    await start(start_upload)


async def test_the_limits_are_those_of_one_author(start_upload: StartUpload):
    for _ in range(LIMITS.max_open_uploads):
        await start(start_upload)

    await start_upload(uuid7(), "Dogs", "", "video/mp4", 40 * MiB)


async def test_an_upload_that_is_cancelled_frees_a_place_but_still_counts_for_the_day(
    database: InMemoryDatabase, storage: FakeStorage
):
    cancel = CancelUpload(lambda: InMemoryUnitOfWork(database), storage)
    start_upload = StartUpload(lambda: InMemoryUnitOfWork(database), storage, lambda: NOW, LIMITS)
    for _ in range(LIMITS.max_uploads_per_day):  # start and cancel: nothing is ever open, and the day is used up
        started = await start(start_upload)
        await cancel(AUTHOR, started.video_id)

    with pytest.raises(QuotaExceeded):
        await start(start_upload)


async def test_an_open_upload_older_than_the_bucket_keeps_its_parts_no_longer_takes_a_place(
    database: InMemoryDatabase, storage: FakeStorage
):
    clock = [NOW]
    start_upload = StartUpload(lambda: InMemoryUnitOfWork(database), storage, lambda: clock[0], LIMITS)
    for _ in range(LIMITS.max_open_uploads):
        await start(start_upload)
    with pytest.raises(QuotaExceeded):
        await start(start_upload)

    clock[0] = NOW + LIMITS.open_upload_age + timedelta(seconds=1)  # the storage dropped their parts: they are dead
    await start(start_upload)
