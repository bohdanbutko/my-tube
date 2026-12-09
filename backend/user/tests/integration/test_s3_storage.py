import time
from datetime import timedelta

import httpx
import pytest
from conftest import ACCESS_KEY, BUCKET, SECRET_KEY

from user.adapters.outbound.s3.storage import S3AvatarStorage
from user.application.errors import StorageUnavailable

pytestmark = pytest.mark.integration

HOUR = timedelta(hours=1)
PICTURE = b"\x89PNG" + b"x" * 996


def storage_at(endpoint: str, public_endpoint: str | None = None) -> S3AvatarStorage:
    return S3AvatarStorage(endpoint, public_endpoint or endpoint, ACCESS_KEY, SECRET_KEY, BUCKET)


async def test_a_picture_goes_to_the_storage_with_the_url_and_is_then_found_with_its_size(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    signed = storage.sign_upload("u1/a", "image/png", len(PICTURE), HOUR)

    assert await storage.object_size("u1/a") is None
    # what the browser does: a PUT of the bytes to the URL with the headers it was given
    assert httpx.put(signed.url, content=PICTURE, headers=signed.headers).status_code == 200

    assert await storage.object_size("u1/a") == len(PICTURE)


async def test_a_picture_is_deleted_and_deleting_one_that_is_not_there_is_not_an_error(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    signed = storage.sign_upload("u1/to-delete", "image/png", len(PICTURE), HOUR)
    httpx.put(signed.url, content=PICTURE, headers=signed.headers)

    await storage.delete("u1/to-delete")
    await storage.delete("u1/to-delete")

    assert await storage.object_size("u1/to-delete") is None


async def test_a_picture_is_copied_to_another_key_and_keeps_its_size(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    signed = storage.sign_upload("pending/u5", "image/png", len(PICTURE), HOUR)
    httpx.put(signed.url, content=PICTURE, headers=signed.headers)

    await storage.copy("pending/u5", "u5/final")

    assert await storage.object_size("u5/final") == len(PICTURE)
    assert await storage.object_size("pending/u5") == len(PICTURE)  # the source stays


@pytest.mark.parametrize(
    ("headers", "body"),
    [({"Content-Type": "image/png"}, PICTURE + b"more"), ({"Content-Type": "text/html"}, PICTURE)],
    ids=["another-length", "another-type"],
)
async def test_a_file_of_another_length_or_kind_than_the_url_was_made_for_is_refused(
    storage_endpoint: str, headers: dict, body: bytes
):
    storage = storage_at(storage_endpoint)
    signed = storage.sign_upload("u2/a", "image/png", len(PICTURE), HOUR)

    assert httpx.put(signed.url, content=body, headers=headers).status_code == 403
    assert await storage.object_size("u2/a") is None


async def test_a_url_stops_working_after_its_lifetime(storage_endpoint: str):
    storage = storage_at(storage_endpoint)
    signed = storage.sign_upload("u3/a", "image/png", len(PICTURE), timedelta(seconds=1))

    time.sleep(2.5)

    assert httpx.put(signed.url, content=PICTURE, headers=signed.headers).status_code == 403


async def test_a_storage_that_cannot_be_reached_is_unavailable():
    with pytest.raises(StorageUnavailable):
        await storage_at("http://127.0.0.1:1").object_size("u4/a")
