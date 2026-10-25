"""The main of the `video-processing-worker` container (python -m video_processing.worker): takes the jobs
from the queue and has them done (E5-S2…S4)."""

import asyncio
import signal
from datetime import UTC, datetime

from mytube_common.observability import setup_logging
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_processing.adapters.inbound.rabbitmq.worker import TranscodingWorker
from video_processing.adapters.outbound.ffmpeg.toolkit import FfmpegToolkit
from video_processing.adapters.outbound.local_files import temporary_directory
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.adapters.outbound.s3.storage import S3ObjectStorage
from video_processing.application.ports import MediaToolkit
from video_processing.application.process_video import ProcessingLimits, ProcessVideo
from video_processing.settings import WorkerSettings
from video_processing.supervision import keep_running


async def run_worker(settings: WorkerSettings, media: MediaToolkit, stop: asyncio.Event) -> None:
    """Works until `stop` is set; the job in hand is finished or given back first (see `TranscodingWorker`)."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    process = ProcessVideo(
        lambda: PostgresUnitOfWork(sessions, settings.processed_bucket),
        S3ObjectStorage(
            settings.storage_endpoint, settings.storage_access_key, settings.storage_secret_key.get_secret_value()
        ),
        media,
        lambda: datetime.now(UTC),
        ProcessingLimits(max_duration_seconds=settings.max_duration_minutes * 60),
        settings.processed_bucket,
        lambda: temporary_directory(settings.work_dir),
    )
    worker = TranscodingWorker(settings.rabbitmq_url, process, settings.grace_seconds, settings.retry_pause_seconds)
    try:
        await keep_running(lambda: worker.run(stop), stop, "the worker")
    finally:
        await engine.dispose()


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    await run_worker(WorkerSettings(), FfmpegToolkit(), stop)


def main() -> None:
    setup_logging()
    asyncio.run(_main())


if __name__ == "__main__":
    main()
