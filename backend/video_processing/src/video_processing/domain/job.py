from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID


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
    """The work of turning the raw file of a video into HLS and a preview; one per video."""

    video_id: UUID
    source: RawFile
    status: JobStatus
    created_at: datetime
    enqueued_at: datetime | None  # when the queue took the job; None while it is only known here

    @classmethod
    def new(cls, video_id: UUID, source: RawFile, now: datetime) -> TranscodingJob:
        return cls(video_id, source, JobStatus.QUEUED, now, None)

    def enqueued(self, at: datetime) -> TranscodingJob:
        return replace(self, enqueued_at=at)
