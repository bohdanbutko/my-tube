from dataclasses import dataclass
from uuid import UUID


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
    """The video cannot be processed. `reason` is a name a program can act on, `message` is for people."""

    video_id: UUID
    reason: str  # not_a_video, too_long, transcoding_failed, source_missing
    message: str


type DomainEvent = VideoReady | VideoFailed
