from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy import MetaData, Table
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer

from mytube_common.outbox import outbox_table


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """One real Postgres for the whole run; every test gets empty tables."""
    with PostgresContainer("postgres:18-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def outbox() -> Table:
    return outbox_table(MetaData())


@pytest.fixture
async def engine(postgres_url: str, outbox: Table) -> AsyncIterator[AsyncEngine]:
    # NullPool: no connection outlives the test's event loop
    engine = create_async_engine(postgres_url, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.run_sync(outbox.metadata.create_all)
    yield engine
    async with engine.begin() as connection:
        await connection.run_sync(outbox.metadata.drop_all)
    await engine.dispose()
