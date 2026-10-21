import time
from datetime import timedelta

import httpx
import pytest
from rustfs import ACCESS_KEY, BUCKET, SECRET_KEY

from video_uploading.adapters.outbound.s3.storage import S3ObjectStorage
from video_uploading.application.errors import StorageUnavailable, UploadNotFound
from video_uploading.application.ports import UploadedPart

pytestmark = pytest.mark.integration

MiB = 1024 * 1024
HOUR = timedelta(hours=1)


def storage_at(endpoint: str, public_endpoint: str | None = None) -> S3ObjectStorage:
    return S3ObjectStorage(endpoint, public_endpoint or endpoint, ACCESS_KEY, SECRET_KEY, BUCKET)


async def test_a_part_goes_to_the_storage_with_the_url_and_is_then_listed(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    upload_id = await storage.start_multipart_upload("v1/source", "video/mp4")
    first = storage.sign_part("v1/source", upload_id, 1, 5 * MiB, HOUR)
    last = storage.sign_part("v1/source", upload_id, 2, 1000, HOUR)

    # what the browser does: a PUT of the bytes to the URL, nothing else
    assert httpx.put(last.url, content=b"b" * 1000).status_code == 200
    assert httpx.put(first.url, content=b"a" * 5 * MiB).status_code == 200

    assert await storage.uploaded_parts("v1/source", upload_id) == [
        UploadedPart(number=1, size=5 * MiB, etag="e1"),
        UploadedPart(number=2, size=1000, etag="e2"),
    ]


async def test_a_part_of_another_length_than_the_url_was_made_for_is_refused_by_the_storage(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    upload_id = await storage.start_multipart_upload("v2/source", "video/mp4")
    part = storage.sign_part("v2/source", upload_id, 1, 100, HOUR)

    assert httpx.put(part.url, content=b"x" * 200).status_code == 403
    assert await storage.uploaded_parts("v2/source", upload_id) == []


async def test_a_url_stops_working_after_its_lifetime(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    upload_id = await storage.start_multipart_upload("v3/source", "video/mp4")
    part = storage.sign_part("v3/source", upload_id, 1, 10, timedelta(seconds=1))

    time.sleep(2.5)

    assert httpx.put(part.url, content=b"x" * 10).status_code == 403


async def test_the_urls_are_made_for_the_address_the_browser_uses_while_the_calls_go_to_the_inner_one(
    storage_endpoint: str,
):
    storage = storage_at(storage_endpoint, public_endpoint="http://localhost:9000")
    upload_id = await storage.start_multipart_upload("v4/source", "video/mp4")  # works over the inner address

    part = storage.sign_part("v4/source", upload_id, 1, 10, HOUR)

    assert part.url.startswith("http://localhost:9000/raw-videos/v4/source?")


async def test_an_upload_the_storage_no_longer_knows_is_not_found(storage_endpoint: str):
    storage = storage_at(storage_endpoint)

    with pytest.raises(UploadNotFound):
        await storage.uploaded_parts("v5/source", "an-upload-that-never-was")


async def test_a_storage_that_cannot_be_reached_is_unavailable():
    storage = storage_at("http://127.0.0.1:1")

    with pytest.raises(StorageUnavailable):
        await storage.start_multipart_upload("v6/source", "video/mp4")
    with pytest.raises(StorageUnavailable):
        await storage.uploaded_parts("v6/source", "any")
