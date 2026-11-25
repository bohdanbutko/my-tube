from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from video_catalog.domain.errors import InvalidTransition


class VideoStatus(StrEnum):
    UPLOADED = "uploaded"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class Rendition:
    name: str  # for example "720p"
    width: int
    height: int
    bitrate: int  # bits per second
    playlist_key: str


@dataclass(frozen=True)
class PlayerData:
    bucket: str
    master_playlist_key: str
    preview_key: str
    duration_seconds: float
    renditions: tuple[Rendition, ...]


@dataclass(frozen=True)
class Video:
    """A video of the catalog. It is made from events of two topics that may be read in any order, so a video is created
    by the first event that mentions it and every event fills only its own part.

    uploaded -> ready | failed, and failed -> ready (the video is processed again). A ready video does not fail and
    never becomes uploaded again.
    """

    video_id: UUID
    status: VideoStatus
    author_id: UUID | None = None  # author, title, and description are None until the upload event is read
    title: str | None = None
    description: str | None = None
    player_data: PlayerData | None = None
    uploaded_at: datetime | None = None  # the time of the upload event; it orders "my videos"
    ready_at: datetime | None = None
    failure_reason: str | None = None
    failure_message: str | None = None

    @classmethod
    def new(cls, video_id: UUID) -> Video:
        return cls(video_id, VideoStatus.UPLOADED)

    def register_upload(self, author_id: UUID, title: str, description: str, at: datetime) -> Video:
        """`at` is the time of the event. A second upload event of the video changes nothing."""
        if self.author_id is not None:
            return self
        return replace(self, author_id=author_id, title=title, description=description, uploaded_at=at)

    def mark_ready(self, player_data: PlayerData, at: datetime) -> Video:
        """`at` is the time of the event, and the first one stays: it orders the feed."""
        return replace(
            self,
            status=VideoStatus.READY,
            player_data=player_data,
            ready_at=self.ready_at or at,
            failure_reason=None,
            failure_message=None,
        )

    def mark_failed(self, reason: str, message: str) -> Video:
        if self.status == VideoStatus.READY:
            raise InvalidTransition(f"the video {self.video_id} is ready and cannot fail")
        return replace(self, status=VideoStatus.FAILED, failure_reason=reason, failure_message=message)
