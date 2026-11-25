from collections.abc import AsyncGenerator

import pytest
from alembic import command
from alembic_support import alembic_config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool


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
        await connection.execute(text("TRUNCATE videos, video_events"))
    await engine.dispose()
