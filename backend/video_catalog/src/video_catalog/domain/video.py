from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import assert_never
from uuid import UUID

from video_catalog.domain.errors import InvalidTransition
from video_catalog.domain.events import ProcessingFailed, UploadRegistered, VideoBecameReady, VideoEvent
from video_catalog.domain.player_data import PlayerData

# The reasons (of `video_processing`) for which the file itself is the problem: processing it again gives the same.
PERMANENT_FAILURES = frozenset({"not_a_video", "too_long", "source_missing"})


class VideoStatus(StrEnum):
    UPLOADED = "uploaded"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class Video:
    """A video of the catalog, kept as the events that happened to it (0040).

    A command method decides: it checks the rules and, when something changes, records an event, which `apply` turns
    into the new state. The state of a video that is loaded is the events replayed (`replay`), and `new_events` are
    those that have not been stored yet.

    The events of a video come from two topics that may be read in any order, so the first event that mentions a video
    starts it, and each event fills only its own part. uploaded -> ready | failed, and failed -> ready (the video is
    processed again). A ready video does not fail and never becomes uploaded again.
    """

    video_id: UUID
    status: VideoStatus = VideoStatus.UPLOADED
    author_id: UUID | None = None  # author, title, and description are None until the upload event is read
    title: str | None = None
    description: str | None = None
    player_data: PlayerData | None = None
    uploaded_at: datetime | None = None  # the time of the upload event; it orders "my videos"
    ready_at: datetime | None = None
    failure_reason: str | None = None
    failure_message: str | None = None
    failure_retryable: bool | None = None
    version: int = 0  # how many events the video has, stored or not
    new_events: tuple[VideoEvent, ...] = field(default=(), compare=False)

    @classmethod
    def new(cls, video_id: UUID) -> Video:
        return cls(video_id)

    @classmethod
    def replay(cls, video_id: UUID, events: list[VideoEvent]) -> Video:
        video = cls.new(video_id)
        for event in events:
            video = video.apply(event)
        return video

    def apply(self, event: VideoEvent) -> Video:
        """The state after an event. It only records what happened: whether it may happen was decided before."""
        match event:
            case UploadRegistered():
                changed = replace(
                    self,
                    author_id=event.author_id,
                    title=event.title,
                    description=event.description,
                    uploaded_at=event.at,
                )
            case VideoBecameReady():
                changed = replace(
                    self,
                    status=VideoStatus.READY,
                    player_data=event.player_data,
                    ready_at=self.ready_at or event.at,  # the first time stays: it orders the feed
                    failure_reason=None,
                    failure_message=None,
                    failure_retryable=None,
                )
            case ProcessingFailed():
                changed = replace(
                    self,
                    status=VideoStatus.FAILED,
                    failure_reason=event.reason,
                    failure_message=event.message,
                    failure_retryable=event.retryable,
                )
            case _:
                assert_never(event)
        return replace(changed, version=self.version + 1)

    def _record(self, event: VideoEvent) -> Video:
        return replace(self.apply(event), new_events=(*self.new_events, event))

    def register_upload(self, author_id: UUID, title: str, description: str, at: datetime) -> Video:
        """`at` is the time of the event. A second upload event of the video changes nothing."""
        if self.author_id is not None:
            return self
        return self._record(UploadRegistered(author_id, title, description, at))

    def mark_ready(self, player_data: PlayerData, at: datetime) -> Video:
        """`at` is the time of the event. The same player data again changes nothing; other data (the video was
        processed again) is recorded, and the first time stays."""
        if self.status == VideoStatus.READY and self.player_data == player_data:
            return self
        return self._record(VideoBecameReady(player_data, at))

    def mark_failed(self, reason: str, message: str) -> Video:
        if self.status == VideoStatus.READY:
            raise InvalidTransition(f"the video {self.video_id} is ready and cannot fail")
        if self.status == VideoStatus.FAILED and (self.failure_reason, self.failure_message) == (reason, message):
            return self
        return self._record(ProcessingFailed(reason, message, retryable=reason not in PERMANENT_FAILURES))
