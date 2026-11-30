from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from video_processing.domain.errors import InvalidTransition
from video_processing.domain.events import FailureReason


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class RawFile:
    """Where the uploaded file of a video is, and what it is, as the event of the upload told."""

    bucket: str
    key: str
    content_type: str
    size: int  # bytes


@dataclass(frozen=True)
class TranscodingJob:
    """The work of turning the raw file of a video into HLS and a preview; one per video.

    queued -> processing -> ready | failed. A failed attempt sends the job back to the queue, until the attempts run
    out and the job fails for good. A worker may also give a job back when it has to stop (not an attempt), and take
    over a job of one that died (the attempt that died counts). A job that is over stays over.
    """

    video_id: UUID
    source: RawFile
    status: JobStatus
    created_at: datetime
    enqueued_at: datetime | None  # when the queue of the workers took the job; None while it is only known here
    started_at: datetime | None = None
    finished_at: datetime | None = None
    failure_reason: FailureReason | None = None
    attempts: int = 0  # the attempts that failed

    @classmethod
    def new(cls, video_id: UUID, source: RawFile, now: datetime) -> TranscodingJob:
        return cls(video_id, source, JobStatus.QUEUED, now, None)

    def enqueued(self, at: datetime) -> TranscodingJob:
        return replace(self, enqueued_at=at)

    def start(self, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.QUEUED)
        return replace(self, status=JobStatus.PROCESSING, started_at=at)

    def take_over(self, at: datetime, max_attempts: int) -> TranscodingJob:
        """The worker that had the job died: its attempt failed. Fails the job when that was the last one."""
        self._expect(JobStatus.PROCESSING)
        counted = self._count_failed_attempt(at, max_attempts)
        return counted if counted.status == JobStatus.FAILED else replace(counted, started_at=at)

    def attempt_failed(self, at: datetime, max_attempts: int) -> TranscodingJob:
        """Back to the queue for the next attempt, or failed for good when that was the last one."""
        self._expect(JobStatus.PROCESSING)
        counted = self._count_failed_attempt(at, max_attempts)
        if counted.status == JobStatus.FAILED:
            return counted
        return replace(counted, status=JobStatus.QUEUED, started_at=None)

    def finish(self, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.READY, finished_at=at)

    def fail(self, reason: FailureReason, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.FAILED, finished_at=at, failure_reason=reason)

    def retry(self) -> TranscodingJob:
        """The author asks for a job that failed to be done again: a clean slate, to be put in the queue anew."""
        self._expect(JobStatus.FAILED)
        if self.failure_reason is None or not self.failure_reason.can_be_retried:
            raise InvalidTransition(f"a job that failed with {self.failure_reason} cannot help being done again")
        return replace(
            self,
            status=JobStatus.QUEUED,
            enqueued_at=None,
            started_at=None,
            finished_at=None,
            failure_reason=None,
            attempts=0,
        )

    def release(self) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.QUEUED, started_at=None)

    def _count_failed_attempt(self, at: datetime, max_attempts: int) -> TranscodingJob:
        attempts = self.attempts + 1
        if attempts < max_attempts:
            return replace(self, attempts=attempts)
        return replace(
            self,
            status=JobStatus.FAILED,
            finished_at=at,
            failure_reason=FailureReason.RETRIES_EXHAUSTED,
            attempts=attempts,
        )

    def _expect(self, status: JobStatus) -> None:
        if self.status != status:
            raise InvalidTransition(f"a job that is {self.status} cannot do this; it must be {status}")
