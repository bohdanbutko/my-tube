from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class FailureReason(StrEnum):
    """Why a video failed: a name a program can act on (the `reason` of `VideoFailed`)."""

    NOT_A_VIDEO = "not_a_video"
    TRANSCODING_FAILED = "transcoding_failed"
    TOO_LONG = "too_long"
    TOO_LARGE = "too_large"
    SOURCE_MISSING = "source_missing"
    RETRIES_EXHAUSTED = "retries_exhausted"

    @property
    def can_be_retried(self) -> bool:
        """Whether doing the job again could help: not when the file itself is the problem (the same rule as
        `retryable` of `video_catalog`, which tells it to the author)."""
        return self in {FailureReason.TRANSCODING_FAILED, FailureReason.RETRIES_EXHAUSTED}


@dataclass(frozen=True)
class Rendition:
    """One version of the video at one resolution, as an HLS playlist."""

    name: str  # for example "720p"
    width: int
    height: int
    bitrate: int  # bits per second
    playlist_key: str


@dataclass(frozen=True)
class VideoReady:
    """The video is processed and can be watched. Where everything is and what it is, for the services that follow."""

    video_id: UUID
    bucket: str  # of the processed videos; the keys below are in it
    master_playlist_key: str  # the HLS manifest that lists the renditions
    preview_key: str
    duration_seconds: float
    renditions: tuple[Rendition, ...]


@dataclass(frozen=True)
class VideoFailed:
    """The video cannot be processed. `message` is for people."""

    video_id: UUID
    reason: FailureReason
    message: str


type DomainEvent = VideoReady | VideoFailed
