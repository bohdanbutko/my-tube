import time
from collections.abc import AsyncGenerator, Iterator

import httpx
import pytest
from alembic import command
from alembic_support import alembic_config
from rustfs import PROCESSED_BUCKET, RAW_BUCKET, STORAGE_ACCESS_KEY, STORAGE_SECRET_KEY, s3_client
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

USER = "processing"
PASSWORD = "processing-password"


@pytest.fixture(scope="session")
def rabbitmq_url() -> Iterator[str]:
    """One real RabbitMQ (the broker of the stack) for the whole run."""
    container = (
        DockerContainer("rabbitmq:4.3.7-management-alpine")
        .with_exposed_ports(5672)
        .with_env("RABBITMQ_DEFAULT_USER", USER)
        .with_env("RABBITMQ_DEFAULT_PASS", PASSWORD)
        .waiting_for(LogMessageWaitStrategy("Server startup complete").with_startup_timeout(90))
    )
    with container:
        time.sleep(0.5)
        yield f"amqp://{USER}:{PASSWORD}@{container.get_container_host_ip()}:{container.get_exposed_port(5672)}/"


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
        await connection.execute(text("TRUNCATE processing_jobs, outbox"))
    await engine.dispose()


@pytest.fixture(scope="session")
def storage_endpoint() -> Iterator[str]:
    """One real RustFS (the object storage of the stack) for the whole run, with the buckets of the videos."""
    container = (
        DockerContainer("rustfs/rustfs:1.0.1")
        .with_exposed_ports(9000)
        .with_env("RUSTFS_ADDRESS", ":9000")
        .with_env("RUSTFS_VOLUMES", "/data")
        .with_env("RUSTFS_ACCESS_KEY", STORAGE_ACCESS_KEY)
        .with_env("RUSTFS_SECRET_KEY", STORAGE_SECRET_KEY)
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
        client = s3_client(endpoint)
        for bucket in (RAW_BUCKET, PROCESSED_BUCKET):
            client.create_bucket(Bucket=bucket)
        yield endpoint
