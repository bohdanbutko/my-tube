import time
from collections.abc import AsyncGenerator, Iterator
from uuid import uuid4

import boto3
import httpx
import pytest
from alembic import command
from alembic_support import alembic_config
from botocore.config import Config
from fastapi import FastAPI
from flow_support import MiB
from mytube_common.testing.auth import SigningKey, jwks_http
from rustfs import ACCESS_KEY, BUCKET, SECRET_KEY
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from video_uploading.bootstrap import create_app
from video_uploading.settings import Settings


@pytest.fixture(scope="session")
def storage_endpoint() -> Iterator[str]:
    """One real RustFS (the object storage of the stack) for the whole run, with the bucket of the raw videos."""
    container = (
        DockerContainer("rustfs/rustfs:1.0.1")
        .with_exposed_ports(9000)
        .with_env("RUSTFS_ADDRESS", ":9000")
        .with_env("RUSTFS_VOLUMES", "/data")
        .with_env("RUSTFS_ACCESS_KEY", ACCESS_KEY)
        .with_env("RUSTFS_SECRET_KEY", SECRET_KEY)
        # the image runs as 10001, which cannot write into a fresh /data; a container of a test may run as root
        .with_kwargs(user="root")
    )
    with container:
        endpoint = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9000)}"
        deadline = time.monotonic() + 30
        while True:
            try:
                if httpx.get(f"{endpoint}/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise TimeoutError("the storage did not start")
            time.sleep(0.5)
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=ACCESS_KEY,
            aws_secret_access_key=SECRET_KEY,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        client.create_bucket(Bucket=BUCKET)
        yield endpoint


@pytest.fixture(scope="session")
def database_url(postgres_url: str) -> str:
    """The Postgres of the run with the schema made by the real migrations."""
    command.upgrade(alembic_config(postgres_url), "head")
    return postgres_url


@pytest.fixture
async def engine(database_url: str) -> AsyncGenerator[AsyncEngine]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    yield engine
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE uploads, outbox"))
    await engine.dispose()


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
