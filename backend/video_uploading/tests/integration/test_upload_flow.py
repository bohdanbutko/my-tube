"""The acceptance criteria of E4-S1 and E4-S2 on the whole service with a real Postgres and a real RustFS (only auth is
fake): a file goes to the storage in parts with the URLs the service issued, an interrupted upload continues, and the
confirmation makes the object, tells the next services once, and refuses an upload that is not whole.
"""

import asyncio

import httpx
import pytest
from db_helpers import rows
from flow_support import SIZE, MiB, send_parts, start
from opentelemetry.sdk.trace import TracerProvider
from rustfs import ACCESS_KEY, BUCKET, SECRET_KEY
from sqlalchemy.ext.asyncio import AsyncEngine

from video_uploading.adapters.outbound.postgres.tables import outbox, uploads
from video_uploading.adapters.outbound.s3.storage import S3ObjectStorage

pytestmark = pytest.mark.integration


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


async def test_the_event_keeps_the_trace_of_the_request_that_confirmed_the_upload(
    client: httpx.AsyncClient, engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("OTEL_SDK_DISABLED", "false")  # the tests switch tracing off; this one needs real spans
    video_id = (await start(client))["video_id"]
    await send_parts(client, video_id, [1, 2, 3])

    with TracerProvider().get_tracer("test").start_as_current_span("request") as request:
        await client.post(f"/uploads/{video_id}/complete")

    (event,) = await rows(engine, outbox)
    context = request.get_span_context()
    assert event["traceparent"].startswith(f"00-{context.trace_id:032x}-{context.span_id:016x}-")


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
