"""The acceptance criteria of E4-S1 and E4-S2 on the whole service with a real Postgres and a real RustFS (only auth is
fake): a file goes to the storage in parts with the URLs the service issued, an interrupted upload continues, and the
confirmation makes the object, tells the next services once, and refuses an upload that is not whole.
"""

import asyncio
from collections.abc import AsyncGenerator
from uuid import uuid4

import httpx
import pytest
from db_helpers import rows
from fake_auth import SigningKey, jwks_http
from fastapi import FastAPI
from rustfs import ACCESS_KEY, BUCKET, SECRET_KEY
from sqlalchemy.ext.asyncio import AsyncEngine

from video_uploading.adapters.outbound.postgres.tables import outbox, uploads
from video_uploading.adapters.outbound.s3.storage import S3ObjectStorage
from video_uploading.bootstrap import create_app
from video_uploading.settings import Settings

pytestmark = pytest.mark.integration

MiB = 1024 * 1024
SIZE = 10 * MiB + 1234  # 5 MiB + 5 MiB + 1234 bytes with the parts of 5 MiB


@pytest.fixture
def public_endpoint(storage_endpoint: str) -> str:
    """Another address of the same storage: the service calls it at one, and tells the browser to use the other."""
    swapped = storage_endpoint.replace("localhost", "127.0.0.1")
    return swapped if swapped != storage_endpoint else storage_endpoint.replace("127.0.0.1", "localhost")


@pytest.fixture
def app(database_url: str, storage_endpoint: str, public_endpoint: str, engine: AsyncEngine) -> FastAPI:
    assert public_endpoint != storage_endpoint
    key = SigningKey()
    app = create_app(
        Settings(
            database_url=database_url,
            storage_endpoint=storage_endpoint,
            storage_public_endpoint=public_endpoint,
            storage_access_key=ACCESS_KEY,
            storage_secret_key=SECRET_KEY,
            storage_bucket=BUCKET,
            part_size=5 * MiB,  # the smallest the storage accepts, so the test sends little
        ),
        jwks_http=jwks_http(key),
    )
    app.state.token = key.token(uuid4())
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    headers = {"Authorization": f"Bearer {app.state.token}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://service", headers=headers
    ) as c:
        yield c


async def start(client: httpx.AsyncClient) -> dict:
    response = await client.post(
        "/uploads", json={"title": "Cats", "description": "", "content_type": "video/mp4", "size": SIZE}
    )
    assert response.status_code == 201
    return response.json()


async def send_parts(client: httpx.AsyncClient, video_id: str, numbers: list[int]) -> None:
    """What the browser does: asks for the URLs, then a PUT of the bytes of each part to its URL, nothing else."""
    signed = (await client.post(f"/uploads/{video_id}/parts", json={"numbers": numbers})).json()["parts"]
    async with httpx.AsyncClient() as storage:
        for part in signed:
            assert (await storage.put(part["url"], content=b"x" * part["length"])).status_code == 200


async def test_a_file_goes_to_the_storage_in_parts_with_the_urls_the_service_issued_and_an_interruption_costs_one_part(
    client: httpx.AsyncClient, public_endpoint: str
):
    started = await start(client)
    video_id = started["video_id"]
    assert (started["part_size"], started["parts_count"]) == (5 * MiB, 3)

    signed = (await client.post(f"/uploads/{video_id}/parts", json={"numbers": [1, 3]})).json()["parts"]
    assert all(part["url"].startswith(public_endpoint) for part in signed)  # signed for the address of the browser
    await send_parts(client, video_id, [1, 3])  # the second part is lost: the net dropped

    progress = (await client.get(f"/uploads/{video_id}")).json()
    assert progress["uploaded"] == [{"number": 1, "size": 5 * MiB}, {"number": 3, "size": 1234}]

    # after the drop the client asks what is missing and sends only that
    await send_parts(client, video_id, [2])
    assert [p["number"] for p in (await client.get(f"/uploads/{video_id}")).json()["uploaded"]] == [1, 2, 3]


async def test_confirming_a_whole_upload_makes_the_object_and_writes_one_event(
    client: httpx.AsyncClient, engine: AsyncEngine, storage_endpoint: str
):
    video_id = (await start(client))["video_id"]
    await send_parts(client, video_id, [1, 2, 3])

    response = await client.post(f"/uploads/{video_id}/complete")

    assert response.status_code == 200
    storage = S3ObjectStorage(storage_endpoint, storage_endpoint, ACCESS_KEY, SECRET_KEY, BUCKET)
    assert await storage.object_size(f"{video_id}/source") == SIZE
    (event,) = await rows(engine, outbox)
    assert (event["topic"], event["type"], event["key"]) == (
        "video-uploads",
        "mytube.video_uploading.VideoUploaded",
        video_id,
    )
    assert (event["payload"]["bucket"], event["payload"]["object_key"]) == (BUCKET, f"{video_id}/source")
    (upload,) = await rows(engine, uploads)
    assert upload["status"] == "confirmed"


async def test_an_upload_that_is_not_whole_is_refused_with_the_missing_parts_and_nothing_is_written(
    client: httpx.AsyncClient, engine: AsyncEngine, storage_endpoint: str
):
    video_id = (await start(client))["video_id"]
    await send_parts(client, video_id, [1, 3])

    response = await client.post(f"/uploads/{video_id}/complete")

    assert response.status_code == 409
    assert response.json()["detail"]["missing_parts"] == [2]
    assert await rows(engine, outbox) == []
    storage = S3ObjectStorage(storage_endpoint, storage_endpoint, ACCESS_KEY, SECRET_KEY, BUCKET)
    assert await storage.object_size(f"{video_id}/source") is None

    await send_parts(client, video_id, [2])  # the client sends what was missing and asks again
    assert (await client.post(f"/uploads/{video_id}/complete")).status_code == 200


async def test_confirming_again_and_confirming_at_the_same_moment_write_the_event_once(
    client: httpx.AsyncClient, engine: AsyncEngine
):
    first = (await start(client))["video_id"]
    await send_parts(client, first, [1, 2, 3])
    second = (await start(client))["video_id"]
    await send_parts(client, second, [1, 2, 3])

    await client.post(f"/uploads/{first}/complete")
    again = await client.post(f"/uploads/{first}/complete")
    at_once = await asyncio.gather(*(client.post(f"/uploads/{second}/complete") for _ in range(20)))

    assert again.status_code == 200
    assert [response.status_code for response in at_once] == [200] * 20
    assert sorted(event["key"] for event in await rows(engine, outbox)) == sorted([first, second])  # one each
