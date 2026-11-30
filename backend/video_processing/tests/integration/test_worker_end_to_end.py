import asyncio
import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid7

import pytest
from db_helpers import rows
from in_memory import FakeMedia
from rabbit import drain
from rustfs import PROCESSED_BUCKET, RAW_BUCKET, STORAGE_ACCESS_KEY, STORAGE_SECRET_KEY, s3_client
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from video_processing.adapters.outbound.ffmpeg.toolkit import FfmpegToolkit
from video_processing.adapters.outbound.postgres.tables import outbox, processing_jobs
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.adapters.outbound.rabbitmq.job_queue import RabbitMqJobQueue
from video_processing.adapters.outbound.rabbitmq.topology import DEAD_LETTER_QUEUE
from video_processing.application.errors import UnplayableMedia
from video_processing.domain.events import FailureReason
from video_processing.domain.job import RawFile, TranscodingJob
from video_processing.settings import WorkerSettings
from video_processing.worker import run_worker

pytestmark = pytest.mark.integration


@pytest.fixture
def settings(database_url: str, rabbitmq_url: str, storage_endpoint: str, tmp_path: Path) -> WorkerSettings:
    return WorkerSettings(
        database_url=database_url,
        rabbitmq_url=rabbitmq_url,
        storage_endpoint=storage_endpoint,
        storage_access_key=STORAGE_ACCESS_KEY,
        storage_secret_key=STORAGE_SECRET_KEY,
        processed_bucket=PROCESSED_BUCKET,
        work_dir=tmp_path,
        retry_delay_seconds=0.2,
        max_attempts=2,
    )


async def a_job_in_the_queue(
    engine: AsyncEngine, rabbitmq_url: str, storage_endpoint: str, raw: bytes | None = b"the raw file"
) -> UUID:
    """What E5-S1 leaves: a queued job in the database, a message in the queue, and the raw file in the storage."""
    video_id = uuid7()
    key = f"{video_id}/source"
    if raw is not None:
        s3_client(storage_endpoint).put_object(Bucket=RAW_BUCKET, Key=key, Body=raw)
    job = TranscodingJob.new(video_id, RawFile(RAW_BUCKET, key, "video/mp4", 12), datetime.now(UTC))
    uow: Callable[[], PostgresUnitOfWork] = lambda: PostgresUnitOfWork(  # noqa: E731
        async_sessionmaker(engine, expire_on_commit=False)
    )
    async with uow() as unit_of_work:
        await unit_of_work.jobs.add_if_absent(job)
        await unit_of_work.commit()
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        await queue.enqueue(video_id)
    finally:
        await queue.close()
    return video_id


async def job_row(engine: AsyncEngine, video_id: UUID) -> dict:
    return next(dict(r) for r in await rows(engine, processing_jobs) if r["video_id"] == video_id)


async def until_over(engine: AsyncEngine, video_id: UUID, timeout: float = 30) -> dict:
    async with asyncio.timeout(timeout):
        while (row := await job_row(engine, video_id))["status"] in ("queued", "processing"):
            await asyncio.sleep(0.1)
    return row


async def test_a_queued_job_is_done_its_files_are_stored_and_the_result_is_in_the_outbox(
    settings: WorkerSettings, engine: AsyncEngine, rabbitmq_url: str, storage_endpoint: str, tmp_path: Path
):
    video_id = await a_job_in_the_queue(engine, rabbitmq_url, storage_endpoint)
    stop = asyncio.Event()
    worker = asyncio.create_task(run_worker(settings, FakeMedia(), stop))
    try:
        row = await until_over(engine, video_id)
    finally:
        stop.set()
        await asyncio.wait_for(worker, timeout=30)

    assert (row["status"], row["failure_reason"]) == ("ready", None)
    listed = s3_client(storage_endpoint).list_objects_v2(Bucket=PROCESSED_BUCKET, Prefix=f"{video_id}/")["Contents"]
    (event,) = [e for e in await rows(engine, outbox) if e["key"] == str(video_id)]
    prefix = event["payload"]["master_playlist_key"].removesuffix("hls/master.m3u8")  # {video_id}/{run}/
    assert prefix.startswith(f"{video_id}/")
    assert sorted(o["Key"] for o in listed) == [
        f"{prefix}hls/720p/000.ts",
        f"{prefix}hls/720p/index.m3u8",
        f"{prefix}hls/master.m3u8",
        f"{prefix}preview.jpg",
    ]
    assert (event["topic"], event["type"]) == ("video-processing", "mytube.video_processing.VideoReady")
    assert event["payload"]["bucket"] == PROCESSED_BUCKET
    assert await drain(rabbitmq_url) == []  # the message was answered
    assert list(tmp_path.iterdir()) == []  # nothing of the video stays on the disk


async def test_a_real_video_is_turned_into_renditions_with_ffmpeg(
    settings: WorkerSettings, engine: AsyncEngine, rabbitmq_url: str, storage_endpoint: str, tmp_path: Path
):
    video = tmp_path / "video.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=3", str(video)],
        check=True,
    )
    video_id = await a_job_in_the_queue(engine, rabbitmq_url, storage_endpoint, raw=video.read_bytes())
    stop = asyncio.Event()
    worker = asyncio.create_task(run_worker(settings, FfmpegToolkit(), stop))
    try:
        row = await until_over(engine, video_id, timeout=60)
    finally:
        stop.set()
        await asyncio.wait_for(worker, timeout=30)

    assert (row["status"], row["failure_reason"]) == ("ready", None)
    listed = s3_client(storage_endpoint).list_objects_v2(Bucket=PROCESSED_BUCKET, Prefix=f"{video_id}/")["Contents"]
    (event,) = [e for e in await rows(engine, outbox) if e["key"] == str(video_id)]
    prefix = event["payload"]["master_playlist_key"].removesuffix("hls/master.m3u8")
    keys = {o["Key"].removeprefix(prefix) for o in listed}
    assert {"hls/master.m3u8", "hls/360p/index.m3u8", "preview.jpg"} <= keys
    assert event["payload"]["duration_seconds"] == pytest.approx(3, abs=0.5)
    assert [r["name"] for r in event["payload"]["renditions"]] == ["360p"]


@pytest.mark.parametrize("what", ["the raw file is missing", "the file is not a video"])
async def test_a_job_that_cannot_be_done_fails_with_a_reason_and_is_answered_instead_of_hanging(
    settings: WorkerSettings, engine: AsyncEngine, rabbitmq_url: str, storage_endpoint: str, what: str
):
    missing = what == "the raw file is missing"
    video_id = await a_job_in_the_queue(engine, rabbitmq_url, storage_endpoint, raw=None if missing else b"junk")
    media = FakeMedia()
    media.info = UnplayableMedia(FailureReason.NOT_A_VIDEO, "the file has no video stream")
    stop = asyncio.Event()
    worker = asyncio.create_task(run_worker(settings, media, stop))
    try:
        row = await until_over(engine, video_id)
    finally:
        stop.set()
        await asyncio.wait_for(worker, timeout=30)

    reason = "source_missing" if missing else "not_a_video"
    assert (row["status"], row["failure_reason"]) == ("failed", reason)
    (event,) = [e for e in await rows(engine, outbox) if e["key"] == str(video_id)]
    assert (event["type"], event["payload"]["reason"]) == ("mytube.video_processing.VideoFailed", reason)
    assert await drain(rabbitmq_url) == []


class FailingMedia(FakeMedia):
    async def probe(self, path: Path):
        await super().probe(path)
        raise OSError("the disk is full")


async def test_a_job_that_fails_every_attempt_ends_failed_in_the_dead_letter_queue_and_tells_the_video(
    settings: WorkerSettings, engine: AsyncEngine, rabbitmq_url: str, storage_endpoint: str
):
    video_id = await a_job_in_the_queue(engine, rabbitmq_url, storage_endpoint)
    media = FailingMedia()
    stop = asyncio.Event()
    worker = asyncio.create_task(run_worker(settings, media, stop))
    try:
        row = await until_over(engine, video_id)
        await asyncio.sleep(0.5)  # the broker moves the message to the dead letter queue
    finally:
        stop.set()
        await asyncio.wait_for(worker, timeout=30)

    assert (row["status"], row["failure_reason"], row["attempts"]) == ("failed", "retries_exhausted", 2)
    assert media.probed == 2
    (event,) = [e for e in await rows(engine, outbox) if e["key"] == str(video_id)]
    assert (event["type"], event["payload"]["reason"]) == ("mytube.video_processing.VideoFailed", "retries_exhausted")
    assert [json.loads(m.body)["video_id"] for m in await drain(rabbitmq_url, DEAD_LETTER_QUEUE)] == [str(video_id)]
    assert await drain(rabbitmq_url) == []
