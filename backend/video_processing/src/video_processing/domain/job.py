from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from video_processing.domain.errors import InvalidTransition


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

    queued -> processing -> ready | failed. A worker may give a job back (processing -> queued) when it has to stop, and
    a worker may take over a job of one that died (processing -> processing). A job that is over stays over.
    """

    video_id: UUID
    source: RawFile
    status: JobStatus
    created_at: datetime
    enqueued_at: datetime | None  # when the queue of the workers took the job; None while it is only known here
    started_at: datetime | None = None
    finished_at: datetime | None = None
    failure_reason: str | None = None

    @classmethod
    def new(cls, video_id: UUID, source: RawFile, now: datetime) -> TranscodingJob:
        return cls(video_id, source, JobStatus.QUEUED, now, None)

    def enqueued(self, at: datetime) -> TranscodingJob:
        return replace(self, enqueued_at=at)

    def start(self, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.QUEUED)
        return replace(self, status=JobStatus.PROCESSING, started_at=at)

    def take_over(self, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, started_at=at)

    def finish(self, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.READY, finished_at=at)

    def fail(self, reason: str, at: datetime) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.FAILED, finished_at=at, failure_reason=reason)

    def release(self) -> TranscodingJob:
        self._expect(JobStatus.PROCESSING)
        return replace(self, status=JobStatus.QUEUED, started_at=None)

    def _expect(self, status: JobStatus) -> None:
        if self.status != status:
            raise InvalidTransition(f"a job that is {self.status} cannot do this; it must be {status}")
