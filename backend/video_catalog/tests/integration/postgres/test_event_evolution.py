import json
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from db_helpers import rows
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from video_catalog.domain.video import VideoStatus
from video_catalog.infrastructure.postgres.projection_rebuild import rebuild_projection
from video_catalog.infrastructure.postgres.tables import videos
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

pytestmark = pytest.mark.integration

AT = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = uuid7()


async def stored_in_the_old_shape(engine: AsyncEngine, video_id: UUID) -> None:
    """A stream as it was written before `retryable` existed: version 1 of the failure, a reason and a message only."""
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO video_events (video_id, version, type, schema_version, data) VALUES"
                " (:id, 1, 'UploadRegistered', 1, CAST(:uploaded AS jsonb)),"
                " (:id, 2, 'ProcessingFailed', 1, CAST(:failed AS jsonb))"
            ),
            {
                "id": video_id,
                "uploaded": json.dumps(
                    {"author_id": str(AUTHOR), "title": "Old", "description": "t", "at": AT.isoformat()}
                ),
                "failed": '{"reason": "too_long", "message": "an hour"}',
            },
        )


async def test_a_stream_of_old_and_new_events_is_loaded_and_changed_like_any_other(
    unit_of_work: Callable[[], PostgresUnitOfWork], engine
):
    video_id = uuid7()
    await stored_in_the_old_shape(engine, video_id)

    async with unit_of_work() as uow:  # the old events are read through the upcaster, a new one is written after them
        video = await uow.videos.get(video_id)
        assert (video.version, video.failure_reason, video.failure_retryable) == (2, "too_long", False)
        await uow.videos.save(video.mark_failed("transcoding_failed", "again"))
        await uow.commit()

    async with unit_of_work() as uow:
        loaded = await uow.videos.get(video_id)
    assert (loaded.version, loaded.failure_reason, loaded.failure_retryable) == (3, "transcoding_failed", True)
    versions = await engine_versions(engine, video_id)
    assert versions == [(1, 1), (2, 1), (3, 3)]  # the old records stay as they were written


async def test_the_rebuild_reads_old_and_new_events_alike(engine: AsyncEngine):
    video_id = uuid7()
    await stored_in_the_old_shape(engine, video_id)

    assert await rebuild_projection(engine) == 1

    [row] = await rows(engine, videos)
    assert (row["video_id"], row["status"], row["failure_reason"]) == (video_id, VideoStatus.FAILED.value, "too_long")


async def engine_versions(engine: AsyncEngine, video_id: UUID) -> list[tuple[int, int]]:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("SELECT version, schema_version FROM video_events WHERE video_id = :id ORDER BY version"),
            {"id": video_id},
        )
        return [(row.version, row.schema_version) for row in result]
