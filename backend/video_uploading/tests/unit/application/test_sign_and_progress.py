from datetime import timedelta
from uuid import uuid7

import pytest
from in_memory import LIMITS, NOW, FakeStorage, InMemoryDatabase, InMemoryUnitOfWork, MiB

from video_uploading.application.errors import StorageUnavailable, UploadNotFound
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.ports import UploadedPart
from video_uploading.application.sign_parts import SignParts
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.errors import InvalidParts
from video_uploading.domain.upload import UploadStatus

AUTHOR = uuid7()


@pytest.fixture
def sign_parts(database: InMemoryDatabase, storage: FakeStorage) -> SignParts:
    return SignParts(lambda: InMemoryUnitOfWork(database), storage, lambda: NOW, LIMITS)


@pytest.fixture
def get_upload(database: InMemoryDatabase, storage: FakeStorage) -> GetUpload:
    return GetUpload(lambda: InMemoryUnitOfWork(database), storage)


@pytest.fixture
async def video_id(start_upload: StartUpload):
    started = await start_upload(AUTHOR, "Cats", "", "video/mp4", 40 * MiB)  # 16 + 16 + 8 MiB
    return started.video_id


async def test_the_urls_of_the_parts_carry_the_exact_length_of_each_part_and_expire_after_the_lifetime(
    sign_parts: SignParts, video_id
):
    signed = await sign_parts(AUTHOR, video_id, [3, 1])

    assert [(part.number, part.length) for part in signed.parts] == [(3, 8 * MiB), (1, 16 * MiB)]
    assert all(f"part={part.number}&length={part.length}" in part.url for part in signed.parts)
    assert signed.expires_at == NOW + timedelta(hours=1)


async def test_the_urls_are_made_for_the_upload_of_the_storage_and_the_object_of_the_video(
    sign_parts: SignParts, video_id
):
    (part,) = (await sign_parts(AUTHOR, video_id, [1])).parts

    assert f"/{video_id}/source?upload=storage-upload-1&" in part.url


@pytest.mark.parametrize("numbers", [[], [0], [4], [1, 1], [1, 2, 3, 1, 2, 3]])
async def test_parts_that_cannot_be_asked_for_are_refused(sign_parts: SignParts, video_id, numbers: list[int]):
    with pytest.raises(InvalidParts):
        await sign_parts(AUTHOR, video_id, numbers)


async def test_no_more_parts_than_the_limit_are_signed_in_one_request(start_upload: StartUpload, sign_parts: SignParts):
    started = await start_upload(AUTHOR, "Long", "", "video/mp4", 8 * 16 * MiB)  # 8 parts, the limit is 5

    with pytest.raises(InvalidParts):
        await sign_parts(AUTHOR, started.video_id, list(range(1, 7)))

    assert len((await sign_parts(AUTHOR, started.video_id, list(range(1, 6)))).parts) == 5


async def test_somebody_elses_upload_and_an_unknown_one_look_the_same(sign_parts: SignParts, video_id):
    with pytest.raises(UploadNotFound):
        await sign_parts(uuid7(), video_id, [1])  # another account
    with pytest.raises(UploadNotFound):
        await sign_parts(AUTHOR, uuid7(), [1])  # no such video


async def test_the_progress_is_what_the_storage_has(get_upload: GetUpload, storage: FakeStorage, video_id):
    storage.uploaded = [
        UploadedPart(number=1, size=16 * MiB, etag="e1"),
        UploadedPart(number=3, size=8 * MiB, etag="e3"),
    ]

    progress = await get_upload(AUTHOR, video_id)

    assert (progress.status, progress.part_size, progress.parts_count) == (UploadStatus.STARTED, 16 * MiB, 3)
    assert progress.uploaded == storage.uploaded


async def test_the_progress_of_somebody_elses_upload_is_not_given(get_upload: GetUpload, video_id):
    with pytest.raises(UploadNotFound):
        await get_upload(uuid7(), video_id)


async def test_when_the_storage_is_down_the_progress_cannot_be_told(
    get_upload: GetUpload, storage: FakeStorage, video_id
):
    storage.down = True

    with pytest.raises(StorageUnavailable):
        await get_upload(AUTHOR, video_id)
