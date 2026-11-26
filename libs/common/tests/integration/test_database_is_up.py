import pytest

from mytube_common.http import database_is_up

pytestmark = pytest.mark.integration


async def test_a_database_that_answers_is_up(engine):
    assert await database_is_up(engine)


async def test_a_database_that_cannot_be_reached_is_down():
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine("postgresql+psycopg://x:x@127.0.0.1:1/x", connect_args={"connect_timeout": 1})
    try:
        assert not await database_is_up(engine)
    finally:
        await engine.dispose()
