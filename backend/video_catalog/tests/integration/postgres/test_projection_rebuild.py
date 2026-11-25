from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest
from db_helpers import rows
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from video_catalog.domain.player_data import PlayerData, Rendition
from video_catalog.infrastructure.postgres.projection_rebuild import rebuild_projection
from video_catalog.infrastructure.postgres.tables import videos
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

pytestmark = pytest.mark.integration

AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = uuid7()
DATA = PlayerData("processed-videos", "v/master.m3u8", "v/preview.jpg", 12.5, (Rendition("360p", 640, 360, 1, "p"),))


async def store(unit_of_work: Callable[[], PostgresUnitOfWork]) -> None:
    """A few videos in every state, made by the commands, so the events and the rows are those of the real thing."""
    for change in (
        lambda v: v.register_upload(AUTHOR, "Waiting", "A text", AT),
        lambda v: v.register_upload(AUTHOR, "Ready", "A text", AT).mark_ready(DATA, AT),
        lambda v: v.register_upload(AUTHOR, "Failed", "A text", AT).mark_failed("not_a_video", "no video stream"),
        lambda v: v.mark_ready(DATA, AT),  # the upload event is not read yet
        lambda v: v.register_upload(AUTHOR, "Before", "A text", AT).change_details(AUTHOR, "After", "Another text"),
    ):
        async with unit_of_work() as uow:
            video = await uow.videos.get(uuid7())
            await uow.videos.save(change(video))
            await uow.commit()


async def by_id(engine: AsyncEngine) -> dict:
    return {row["video_id"]: dict(row) for row in await rows(engine, videos)}


async def test_after_the_table_of_the_screens_is_emptied_the_rebuild_gives_back_the_same_rows(unit_of_work, engine):
    await store(unit_of_work)
    before = await by_id(engine)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE videos"))

    count = await rebuild_projection(engine)

    assert count == 5
    assert await by_id(engine) == before


async def test_the_rebuild_corrects_a_row_that_disagrees_with_the_events_and_drops_one_that_has_no_events(
    unit_of_work, engine
):
    await store(unit_of_work)
    before = await by_id(engine)
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE videos SET title = 'Wrong', status = 'failed'"))
        await connection.execute(text("INSERT INTO videos (video_id, status) VALUES (gen_random_uuid(), 'uploaded')"))

    await rebuild_projection(engine)

    assert await by_id(engine) == before


async def test_a_changed_title_is_what_the_screens_read_and_what_a_rebuild_gives_back(unit_of_work, engine):
    await store(unit_of_work)

    rows_now = await by_id(engine)
    assert {row["title"] for row in rows_now.values()} >= {"After"}
    assert "Before" not in {row["title"] for row in rows_now.values()}
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE videos"))
    await rebuild_projection(engine)
    assert await by_id(engine) == rows_now
