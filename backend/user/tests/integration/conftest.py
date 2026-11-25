import time
from collections.abc import AsyncGenerator, Iterator

import boto3
import httpx
import pytest
from alembic import command
from alembic_support import alembic_config
from botocore.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer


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
        await connection.execute(text("TRUNCATE profiles"))
    await engine.dispose()


ACCESS_KEY, SECRET_KEY, BUCKET = "test-access-key", "test-secret-key", "avatars"


@pytest.fixture(scope="session")
def storage_endpoint() -> Iterator[str]:
    """One real RustFS (the object storage of the stack) for the whole run, with the bucket of the avatars."""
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
