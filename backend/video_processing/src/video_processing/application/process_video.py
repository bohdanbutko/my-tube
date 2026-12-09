import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from uuid import UUID, uuid7

from video_processing.application.errors import ObjectNotFound, StorageUnavailable, UnplayableMedia
from video_processing.application.ports import MediaToolkit, ObjectStorage, UnitOfWork
from video_processing.domain.events import FailureReason, Rendition, VideoFailed, VideoReady
from video_processing.domain.job import JobStatus, TranscodingJob

log = logging.getLogger(__name__)


class Outcome(StrEnum):
    DONE = "done"  # the message of the job is answered (acked): nothing more is to be done with it
    RETRY = "retry"  # an attempt failed, the job is queued again: the message waits in the retry queue
    DEAD = "dead"  # the job failed for good: the message goes to the dead letter queue
    REQUEUE = "requeue"  # the state of the job could not be written: the message comes back at once, as redelivered


@dataclass(frozen=True)
class ProcessingLimits:
    max_duration_seconds: float  # of a video
    max_pixels: int  # of a frame
    max_frame_rate: float
    job_timeout_seconds: float  # of one attempt
    max_attempts: int


class ProcessVideo:
    """The work of a worker on one message of the queue: take the job, make the renditions and the preview, store
    them, and tell the result (E5-S2…S4).

    - A job is taken once; a message that comes back (`redelivered`) for a job in process takes it over.
    - A file that cannot be made into a video fails the job (`VideoFailed`) and the message is answered: trying again
      would not help.
    - Anything else (the storage, the database, a timeout) is not the fault of the video: the attempt is counted and the
      job goes back to the queue, or fails for good when the attempts are over (0037).
    - A worker that is stopped gives the job back without counting an attempt.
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
        new_run: Callable[[], str] = lambda: uuid7().hex,
    ):
        self._unit_of_work = unit_of_work
        self._storage = storage
        self._media = media
        self._now = now
        self._limits = limits
        self._processed_bucket = processed_bucket
        self._work_dir = work_dir
        self._new_run = new_run

    async def __call__(self, video_id: UUID, redelivered: bool) -> Outcome:
        claimed = await self._claim(video_id, redelivered)
        if isinstance(claimed, Outcome):
            if claimed == Outcome.DEAD:
                await self._remove_every_run(video_id)
            return claimed
        try:
            async with asyncio.timeout(self._limits.job_timeout_seconds):
                await self._work(claimed)
        except asyncio.CancelledError:
            await asyncio.shield(self._give_back(video_id))  # the worker is stopping and must leave nothing behind
            raise
        except Exception as error:
            log.exception("an attempt at the job of the video %s failed", video_id)
            outcome = await self._attempt_failed(video_id, error)
            if outcome == Outcome.DEAD:
                await self._remove_every_run(video_id)
            return outcome
        return Outcome.DONE

    async def _claim(self, video_id: UUID, redelivered: bool) -> TranscodingJob | Outcome:
        """The job to work on, or what to do with the message when there is nothing to work on."""
        async with self._unit_of_work() as unit_of_work:
            job = await unit_of_work.jobs.find(video_id, lock=True)
            if job is None:
                return Outcome.DONE
            if job.status == JobStatus.QUEUED:
                job = job.start(self._now())
            elif job.status == JobStatus.PROCESSING and redelivered:
                job = job.take_over(self._now(), self._limits.max_attempts)
            else:
                return Outcome.DONE  # a worker has it, or it is over
            await unit_of_work.jobs.update(job)
            if job.status == JobStatus.FAILED:  # the workers that had it kept dying: it is not run again
                unit_of_work.events.add(self._exhausted(job, "the workers that had the job died"))
            await unit_of_work.commit()
            return Outcome.DEAD if job.status == JobStatus.FAILED else job

    async def _work(self, job: TranscodingJob) -> None:
        run_prefix: str | None = None
        try:
            result: VideoReady | VideoFailed
            result, run_prefix = await self._transcode(job)
        except UnplayableMedia as failure:
            result = VideoFailed(job.video_id, failure.reason, failure.message)
        except ObjectNotFound:
            result = VideoFailed(job.video_id, FailureReason.SOURCE_MISSING, "the raw file is not in the storage")
        told = await self._finish(job.video_id, result)
        await self._remove_what_nothing_points_to(job.video_id, run_prefix, told)

    async def _remove_what_nothing_points_to(self, video_id: UUID, run_prefix: str | None, told: bool) -> None:
        """The files of the runs that died (a worker that was stopped, an attempt that failed half way) stay in the
        bucket, and nothing points to them. The worker whose result stands removes every other run of the video; the
        one that came late (another worker told the result) removes only its own, as the files of the other are the
        ones the catalog now has. The result is told already, so a storage that cannot do it is only logged: the next
        result of the video removes them."""
        try:
            if told:
                await self._storage.delete_prefix(self._processed_bucket, f"{video_id}/", keep=run_prefix)
            elif run_prefix is not None:
                await self._storage.delete_prefix(self._processed_bucket, run_prefix)
        except StorageUnavailable:
            log.warning("the old files of the video %s could not be removed", video_id)

    async def _remove_every_run(self, video_id: UUID) -> None:
        """A job that failed for good has no result, so the catalog points to none of its files."""
        try:
            await self._storage.delete_prefix(self._processed_bucket, f"{video_id}/")
        except StorageUnavailable:
            log.warning("the files of the failed job of the video %s could not be removed", video_id)

    async def _transcode(self, job: TranscodingJob) -> tuple[VideoReady, str]:
        with self._work_dir() as directory:
            source, output = directory / "source", directory / "out"
            output.mkdir()
            await self._storage.download(job.source.bucket, job.source.key, source)
            info = await self._media.probe(source)
            if info.duration_seconds > self._limits.max_duration_seconds:
                limit = self._limits.max_duration_seconds / 60
                raise UnplayableMedia(FailureReason.TOO_LONG, f"the video is longer than {limit:g} minutes")
            if info.width * info.height > self._limits.max_pixels or info.frame_rate > self._limits.max_frame_rate:
                raise UnplayableMedia(FailureReason.TOO_LARGE, "the video has too large a picture or too many frames")
            transcoded = await self._media.transcode(source, info, output)
            # Every run has keys of its own: a file under a key never changes, which is what lets a browser keep it for
            # good, and a video that is processed again must not write over the files a browser may already have.
            prefix = f"{job.video_id}/{self._new_run()}/"
            await self._storage.upload_directory(self._processed_bucket, prefix, output)
        ready = VideoReady(
            video_id=job.video_id,
            bucket=self._processed_bucket,
            master_playlist_key=prefix + transcoded.master_playlist,
            preview_key=prefix + transcoded.preview,
            duration_seconds=info.duration_seconds,
            renditions=tuple(
                Rendition(r.name, r.width, r.height, r.bitrate, prefix + r.playlist) for r in transcoded.renditions
            ),
        )
        return ready, prefix

    async def _finish(self, video_id: UUID, result: VideoReady | VideoFailed) -> bool:
        """Whether this worker told the result."""
        async with self._unit_of_work() as unit_of_work:
            # Locked, and looked at again: another worker may have taken the job over and finished it while this one
            # was slow. Only the one who finds the job in process tells the result.
            job = await unit_of_work.jobs.find(video_id, lock=True)
            if job is None or job.status != JobStatus.PROCESSING:
                return False
            if isinstance(result, VideoReady):
                await unit_of_work.jobs.update(job.finish(self._now()))
            else:
                await unit_of_work.jobs.update(job.fail(result.reason, self._now()))
            unit_of_work.events.add(result)
            await unit_of_work.commit()
            return True

    async def _attempt_failed(self, video_id: UUID, error: Exception) -> Outcome:
        try:
            async with self._unit_of_work() as unit_of_work:
                job = await unit_of_work.jobs.find(video_id, lock=True)
                if job is None or job.status != JobStatus.PROCESSING:
                    return Outcome.DONE  # another worker has taken it over and gone on
                job = job.attempt_failed(self._now(), self._limits.max_attempts)
                await unit_of_work.jobs.update(job)
                if job.status == JobStatus.QUEUED:
                    await unit_of_work.jobs.mark_requeued(video_id, self._now())  # the worker queues the next attempt
                if job.status == JobStatus.FAILED:
                    unit_of_work.events.add(self._exhausted(job, f"the last attempt failed with {_describe(error)}"))
                await unit_of_work.commit()
                return Outcome.DEAD if job.status == JobStatus.FAILED else Outcome.RETRY
        except Exception:
            log.exception("the job of the video %s could not be marked; the message will take it over", video_id)
            return Outcome.REQUEUE

    async def _give_back(self, video_id: UUID) -> None:
        try:
            async with self._unit_of_work() as unit_of_work:
                job = await unit_of_work.jobs.find(video_id, lock=True)
                if job is not None and job.status == JobStatus.PROCESSING:
                    await unit_of_work.jobs.update(job.release())
                    await unit_of_work.commit()
        except Exception:
            log.exception("the job of the video %s could not be given back; the message will take it over", video_id)

    @staticmethod
    def _exhausted(job: TranscodingJob, why: str) -> VideoFailed:
        return VideoFailed(job.video_id, FailureReason.RETRIES_EXHAUSTED, f"{job.attempts} attempts failed; {why}")


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}" if str(error) else type(error).__name__
