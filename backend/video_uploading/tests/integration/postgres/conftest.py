from collections.abc import Callable

import pytest
from rustfs import BUCKET
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_uploading.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork


@pytest.fixture
def unit_of_work(engine: AsyncEngine) -> Callable[[], PostgresUnitOfWork]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: PostgresUnitOfWork(sessions, BUCKET)
