"""The acceptance criterion of E4-S1: the client uploads a file in parts directly to the storage with the issued URLs,
and an interrupted upload can be continued. The whole service on a real Postgres and a real RustFS; only auth is fake.
"""

from uuid import uuid4

import httpx
import pytest
from fake_auth import SigningKey, jwks_http
from fastapi.testclient import TestClient
from rustfs import ACCESS_KEY, BUCKET, SECRET_KEY

from video_uploading.bootstrap import create_app
from video_uploading.settings import Settings

pytestmark = pytest.mark.integration

MiB = 1024 * 1024


@pytest.fixture
def public_endpoint(storage_endpoint: str) -> str:
    """Another address of the same storage: the service calls it at one, and tells the browser to use the other."""
    swapped = storage_endpoint.replace("localhost", "127.0.0.1")
    return swapped if swapped != storage_endpoint else storage_endpoint.replace("127.0.0.1", "localhost")


@pytest.fixture
def client(database_url: str, storage_endpoint: str, public_endpoint: str):
    key = SigningKey()
    assert public_endpoint != storage_endpoint
    settings = Settings(
        database_url=database_url,
        storage_endpoint=storage_endpoint,
        storage_public_endpoint=public_endpoint,
        storage_access_key=ACCESS_KEY,
        storage_secret_key=SECRET_KEY,
        storage_bucket=BUCKET,
        part_size=5 * MiB,  # the smallest the storage accepts, so the test sends little
    )
    with TestClient(create_app(settings, jwks_http=jwks_http(key))) as client:
        client.headers["Authorization"] = f"Bearer {key.token(uuid4())}"
        yield client


def test_a_file_goes_to_the_storage_in_parts_with_the_urls_the_service_issued_and_an_interruption_costs_one_part(
    client: TestClient, public_endpoint: str
):
    started = client.post(
        "/uploads",
        json={"title": "Cats", "description": "", "content_type": "video/mp4", "size": 10 * MiB + 1234},
    ).json()
    video_id, parts_count = started["video_id"], started["parts_count"]
    assert (started["part_size"], parts_count) == (5 * MiB, 3)  # 5 MiB + 5 MiB + 1234 bytes

    signed = client.post(f"/uploads/{video_id}/parts", json={"numbers": [1, 3]}).json()["parts"]
    assert all(part["url"].startswith(public_endpoint) for part in signed)  # signed for the address of the browser
    for part in signed:  # the browser: a PUT of the bytes to the URL; the third part and the first, then the net drops
        assert httpx.put(part["url"], content=b"x" * part["length"]).status_code == 200

    progress = client.get(f"/uploads/{video_id}").json()
    assert progress["uploaded"] == [{"number": 1, "size": 5 * MiB}, {"number": 3, "size": 1234}]

    # after the drop the client asks what is missing and sends only that
    missing = [n for n in range(1, parts_count + 1) if n not in {p["number"] for p in progress["uploaded"]}]
    (part,) = client.post(f"/uploads/{video_id}/parts", json={"numbers": missing}).json()["parts"]
    assert httpx.put(part["url"], content=b"x" * part["length"]).status_code == 200
    assert [p["number"] for p in client.get(f"/uploads/{video_id}").json()["uploaded"]] == [1, 2, 3]
