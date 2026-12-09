import asyncio
import json
import socket
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from uuid import UUID, uuid4, uuid7

import httpx2
import pytest
import uvicorn
from mytube_common.testing.auth import SigningKey, jwks_http
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from notification.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from notification.bootstrap import create_app
from notification.settings import Settings

pytestmark = pytest.mark.integration

ME, SOMEBODY = uuid4(), uuid4()


@pytest.fixture
def key() -> SigningKey:
    return SigningKey()


@asynccontextmanager
async def running(database_url: str, key: SigningKey, **settings: float) -> AsyncGenerator[str]:
    """The real application on a real port (a stream that never ends cannot be read through a test client)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    # The wait is long: only the wake-up of a new entry can make these tests pass in time.
    options = {"stream_wait_seconds": 30, **settings}
    config = Settings(database_url=database_url, jwks_url="http://auth.test/jwks.json", **options)  # ty: ignore[invalid-argument-type]
    server = uvicorn.Server(uvicorn.Config(create_app(config, jwks_http(key)), port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task


@pytest.fixture
async def base_url(database_url: str, engine: AsyncEngine, key: SigningKey) -> AsyncGenerator[str]:
    async with running(database_url, key) as url:
        yield url


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions)


async def tell(unit_of_work, user: UUID, title: str, kind: str = "video_ready", message: str | None = None) -> None:
    async with unit_of_work() as work:
        await work.inbox.add(user, uuid7(), kind, title, message)
        await work.commit()


async def events(response: httpx2.Response) -> AsyncIterator[dict[str, str]]:
    """The events of a stream, the beats left out."""
    event: dict[str, str] = {}
    async for line in response.aiter_lines():
        if not line:
            if event:
                yield event
                event = {}
        elif not line.startswith(":"):
            name, _, value = line.partition(": ")
            event[name] = value


def token(key: SigningKey, user: UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {key.token(user)}"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}], ids=["no-token", "not-a-token"])
async def test_the_stream_needs_a_valid_token(base_url: str, headers: dict[str, str]):
    async with httpx2.AsyncClient() as client:
        response = await client.get(f"{base_url}/notifications/stream", headers=headers)

    assert response.status_code == 401


async def test_what_the_user_is_told_after_connecting_arrives_as_an_event_and_what_is_for_others_does_not(
    base_url: str, key: SigningKey, unit_of_work
):
    await tell(unit_of_work, ME, "Before the page was opened")
    async with httpx2.AsyncClient(timeout=10) as client:
        async with client.stream("GET", f"{base_url}/notifications/stream", headers=token(key, ME)) as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            await tell(unit_of_work, SOMEBODY, "Not for me")
            await tell(unit_of_work, ME, "Cats", "video_failed", "The video is too long.")

            event = await anext(events(response))

    assert event["event"] == "notification"
    assert json.loads(event["data"]) == {
        "video_id": json.loads(event["data"])["video_id"],
        "kind": "video_failed",
        "title": "Cats",
        "message": "The video is too long.",
    }
    assert event["id"].isdigit()


async def test_a_client_that_comes_back_with_the_last_id_gets_what_it_missed(
    base_url: str, key: SigningKey, unit_of_work
):
    async with httpx2.AsyncClient(timeout=10) as client:
        async with client.stream("GET", f"{base_url}/notifications/stream", headers=token(key, ME)) as response:
            await tell(unit_of_work, ME, "First")
            first = await anext(events(response))
        await tell(unit_of_work, ME, "Second")  # while nobody listens
        await tell(unit_of_work, ME, "Third")

        headers = {**token(key, ME), "Last-Event-ID": first["id"]}
        async with client.stream("GET", f"{base_url}/notifications/stream", headers=headers) as response:
            stream = events(response)
            titles = [json.loads((await anext(stream))["data"])["title"] for _ in range(2)]

    assert titles == ["Second", "Third"]


async def test_a_stream_ends_after_its_lifetime_so_the_client_has_to_come_back_with_a_token_that_is_still_good(
    database_url: str, engine: AsyncEngine, key: SigningKey
):
    """The token is looked at only when the stream is opened: a stream that lived for ever would outlive it."""
    async with running(database_url, key, stream_max_seconds=0.3, stream_wait_seconds=0.1) as url:
        async with httpx2.AsyncClient(timeout=10) as client:
            async with client.stream("GET", f"{url}/notifications/stream", headers=token(key, ME)) as response:
                lines = [line async for line in response.aiter_lines()]  # ends by itself

    assert lines  # it was open, and it was the server that closed it


async def test_an_account_has_only_so_many_streams_open_and_a_closed_one_gives_its_place_back(
    database_url: str, engine: AsyncEngine, key: SigningKey
):
    async with running(database_url, key, max_streams_per_account=2) as url, httpx2.AsyncClient(timeout=10) as client:
        async with AsyncExitStack() as open_streams:
            begun = []  # kept: a reader that is dropped closes its connection
            for _ in range(2):
                response = await open_streams.enter_async_context(
                    client.stream("GET", f"{url}/notifications/stream", headers=token(key, ME))
                )
                lines = response.aiter_lines()
                await anext(lines)  # the stream has begun
                begun.append(lines)
            refused = await client.get(f"{url}/notifications/stream", headers=token(key, ME))
            other = await open_streams.enter_async_context(
                client.stream("GET", f"{url}/notifications/stream", headers=token(key, SOMEBODY))
            )

        assert (refused.status_code, other.status_code) == (429, 200)
        assert refused.headers["retry-after"]
        for _ in range(50):  # the place is given back when the server sees the connection closed
            async with client.stream("GET", f"{url}/notifications/stream", headers=token(key, ME)) as again:
                if again.status_code == 200:
                    break
            await asyncio.sleep(0.1)
        assert again.status_code == 200
