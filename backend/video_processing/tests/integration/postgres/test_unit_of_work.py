from collections.abc import Callable

import pytest
from db_helpers import rows
from sqlalchemy.ext.asyncio import AsyncEngine
from test_job_repository import NOW, a_job

from video_processing.adapters.outbound.postgres.tables import outbox, processing_jobs
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.domain.events import FailureReason, Rendition, VideoFailed, VideoReady

pytestmark = pytest.mark.integration

PROCESSED = "processed-videos"


async def test_the_result_and_its_event_are_saved_in_one_commit(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    job = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.commit()
    ready = VideoReady(
        video_id=job.video_id,
        bucket="processed-videos",
        master_playlist_key=f"{job.video_id}/hls/master.m3u8",
        preview_key=f"{job.video_id}/preview.jpg",
        duration_seconds=12.5,
        renditions=(Rendition("720p", 1280, 720, 2_800_000, f"{job.video_id}/hls/720p/index.m3u8"),),
    )

    async with unit_of_work() as uow:
        await uow.jobs.update(job.start(NOW).finish(NOW))
        uow.events.add(ready)
        await uow.commit()

    (row,) = await rows(engine, processing_jobs)
    assert row["status"] == "ready"
    (event,) = await rows(engine, outbox)
    assert (event["topic"], event["type"], event["source"], event["key"]) == (
        "video-processing",
        "mytube.video_processing.VideoReady",
        "video_processing",
        str(job.video_id),
    )
    assert event["payload"] == {
        "video_id": str(job.video_id),
        "bucket": PROCESSED,
        "master_playlist_key": ready.master_playlist_key,
        "preview_key": ready.preview_key,
        "duration_seconds": 12.5,
        "renditions": [
            {
                "name": "720p",
                "width": 1280,
                "height": 720,
                "bitrate": 2_800_000,
                "playlist_key": f"{job.video_id}/hls/720p/index.m3u8",
            }
        ],
    }
    assert event["published_at"] is None


async def test_leaving_without_a_commit_saves_neither_the_result_nor_the_event(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    job = a_job()
    async with unit_of_work() as uow:
        await uow.jobs.add_if_absent(job)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.jobs.update(job.start(NOW).fail(FailureReason.NOT_A_VIDEO, NOW))
        uow.events.add(VideoFailed(job.video_id, FailureReason.NOT_A_VIDEO, "no video stream"))

    (row,) = await rows(engine, processing_jobs)
    assert row["status"] == "queued"
    assert await rows(engine, outbox) == []
