import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from uuid import UUID

from video_processing.application.errors import ObjectNotFound, UnplayableMedia
from video_processing.application.ports import MediaToolkit, ObjectStorage, UnitOfWork
from video_processing.domain.events import Rendition, VideoFailed, VideoReady
from video_processing.domain.job import JobStatus, TranscodingJob

log = logging.getLogger(__name__)


class Outcome(StrEnum):
    DONE = "done"  # the message of the job is answered (acked): nothing more is to be done with it
    RETRY = "retry"  # the job could not be done now: the message goes back to the queue


@dataclass(frozen=True)
class ProcessingLimits:
    max_duration_seconds: float


class ProcessVideo:
    """The work of a worker on one message of the queue: take the job, make the renditions and the preview, store
    them, and tell the result (E5-S2…S4).

    - A job is taken once. A second message of a job that a worker is busy with is answered and left alone; a message
      that comes back (`redelivered`) for a job in process means the worker that had it is gone: the job is taken over.
    - A file that cannot be made into a video fails the job with a reason (`VideoFailed`) and the message is answered:
      trying again would not help, and the job must not hang.
    - Anything else (the storage, the database, a stop of the worker) is not the fault of the video: the job goes back
      to the queue and the message is to be tried again. If even that cannot be written down, the job stays in process,
      and the message that comes back takes it over.
    - The files of the video live in a directory that is removed in every case.
    """

    def __init__(
        self,
        unit_of_work: Callable[[], UnitOfWork],
        storage: ObjectStorage,
        media: MediaToolkit,
        now: Callable[[], datetime],
        limits: ProcessingLimits,
        processed_bucket: str,
        work_dir: Callable[[], AbstractContextManager[Path]],
    ):
        self._unit_of_work = unit_of_work
        self._storage = storage
        self._media = media
        self._now = now
        self._limits = limits
        self._processed_bucket = processed_bucket
        self._work_dir = work_dir

    async def __call__(self, video_id: UUID, redelivered: bool) -> Outcome:
        job = await self._claim(video_id, redelivered)
        if job is None:
            return Outcome.DONE
        try:
            await self._work(job)
        except asyncio.CancelledError:
            await asyncio.shield(self._give_back(video_id))  # the worker is stopping and must leave nothing behind
            raise
        except Exception:
            log.exception("the job of the video %s could not be done now; it goes back to the queue", video_id)
            await self._give_back(video_id)
            return Outcome.RETRY
        return Outcome.DONE

    async def _claim(self, video_id: UUID, redelivered: bool) -> TranscodingJob | None:
        async with self._unit_of_work() as unit_of_work:
            job = await unit_of_work.jobs.find(video_id, lock=True)
            if job is None:
                return None
            if job.status == JobStatus.QUEUED:
                job = job.start(self._now())
            elif job.status == JobStatus.PROCESSING and redelivered:
                job = job.take_over(self._now())
            else:
                return None  # a worker has it, or it is over
            await unit_of_work.jobs.update(job)
            await unit_of_work.commit()
            return job

    async def _work(self, job: TranscodingJob) -> None:
        try:
            result: VideoReady | VideoFailed = await self._transcode(job)
        except UnplayableMedia as failure:
            result = VideoFailed(job.video_id, failure.reason, failure.message)
        except ObjectNotFound:
            result = VideoFailed(job.video_id, "source_missing", "the raw file is not in the storage")
        await self._finish(job.video_id, result)

    async def _transcode(self, job: TranscodingJob) -> VideoReady:
        with self._work_dir() as directory:
            source, output = directory / "source", directory / "out"
            output.mkdir()
            await self._storage.download(job.source.bucket, job.source.key, source)
            info = await self._media.probe(source)
            if info.duration_seconds > self._limits.max_duration_seconds:
                limit = self._limits.max_duration_seconds / 60
                raise UnplayableMedia("too_long", f"the video is longer than {limit:g} minutes")
            transcoded = await self._media.transcode(source, info, output)
            prefix = f"{job.video_id}/"
            await self._storage.upload_directory(self._processed_bucket, prefix, output)
        return VideoReady(
            video_id=job.video_id,
            master_playlist_key=prefix + transcoded.master_playlist,
            preview_key=prefix + transcoded.preview,
            duration_seconds=info.duration_seconds,
            renditions=tuple(
                Rendition(r.name, r.width, r.height, r.bitrate, prefix + r.playlist) for r in transcoded.renditions
            ),
        )

    async def _finish(self, video_id: UUID, result: VideoReady | VideoFailed) -> None:
        async with self._unit_of_work() as unit_of_work:
            # Locked, and looked at again: another worker may have taken the job over and finished it while this one
            # was slow. Only the one who finds the job in process tells the result.
            job = await unit_of_work.jobs.find(video_id, lock=True)
            if job is None or job.status != JobStatus.PROCESSING:
                return
            if isinstance(result, VideoReady):
                await unit_of_work.jobs.update(job.finish(self._now()))
            else:
                await unit_of_work.jobs.update(job.fail(result.reason, self._now()))
            unit_of_work.events.add(result)
            await unit_of_work.commit()

    async def _give_back(self, video_id: UUID) -> None:
        try:
            async with self._unit_of_work() as unit_of_work:
                job = await unit_of_work.jobs.find(video_id, lock=True)
                if job is not None and job.status == JobStatus.PROCESSING:
                    await unit_of_work.jobs.update(job.release())
                    await unit_of_work.commit()
        except Exception:
            log.exception("the job of the video %s could not be given back; the message will take it over", video_id)
