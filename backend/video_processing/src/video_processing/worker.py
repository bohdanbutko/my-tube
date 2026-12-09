"""The main of the `video-processing-worker` container: python -m video_processing.worker."""

import asyncio
from datetime import UTC, datetime

from mytube_common.process import keep_running, run_process
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_processing.adapters.inbound.rabbitmq.worker import TranscodingWorker
from video_processing.adapters.outbound.ffmpeg.toolkit import FfmpegToolkit
from video_processing.adapters.outbound.local_files import temporary_directory
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.adapters.outbound.s3.storage import S3ObjectStorage
from video_processing.application.ports import MediaToolkit
from video_processing.application.process_video import ProcessingLimits, ProcessVideo
from video_processing.settings import WorkerSettings


async def run_worker(settings: WorkerSettings, media: MediaToolkit, stop: asyncio.Event) -> None:
    """Works until `stop` is set; the job in hand is finished or given back first (see `TranscodingWorker`)."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    process = ProcessVideo(
        lambda: PostgresUnitOfWork(sessions),
        S3ObjectStorage(
            settings.storage_endpoint, settings.storage_access_key, settings.storage_secret_key.get_secret_value()
        ),
        media,
        lambda: datetime.now(UTC),
        ProcessingLimits(
            max_duration_seconds=settings.max_duration_minutes * 60,
            max_pixels=settings.max_pixels,
            max_frame_rate=settings.max_frame_rate,
            job_timeout_seconds=settings.job_timeout_minutes * 60,
            max_attempts=settings.max_attempts,
        ),
        settings.processed_bucket,
        lambda: temporary_directory(settings.work_dir),
    )
    worker = TranscodingWorker(
        settings.rabbitmq_url,
        process,
        settings.grace_seconds,
        settings.retry_delay_seconds,
        settings.requeue_pause_seconds,
    )
    try:
        await keep_running(lambda: worker.run(stop), stop, "the worker")
    finally:
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_worker(WorkerSettings(), FfmpegToolkit(), stop))


if __name__ == "__main__":
    main()
