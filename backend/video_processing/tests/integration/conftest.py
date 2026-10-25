import time
from collections.abc import AsyncGenerator, Iterator

import pytest
from alembic import command
from alembic_support import alembic_config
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
