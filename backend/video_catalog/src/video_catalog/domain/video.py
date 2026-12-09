import unicodedata
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import assert_never
from uuid import UUID

from video_catalog.domain.errors import InvalidDetails, InvalidTransition, NotTheAuthor, UnknownVideo
from video_catalog.domain.events import (
    DetailsChanged,
    ProcessingFailed,
    ProcessingRestarted,
    UploadRegistered,
    VideoBecameReady,
    VideoEvent,
)
from video_catalog.domain.player_data import PlayerData

# The reasons (of `video_processing`) for which the file itself is the problem: processing it again gives the same.
# The same list as `can_be_retried` of `video_processing`, and as a list of what helps, not of what does not: a reason
# that is added to one service and not yet known here must not be offered for a retry that the other would refuse.
RETRYABLE_FAILURES = frozenset({"transcoding_failed", "retries_exhausted"})


MAX_TITLE_LENGTH = 100  # as at the upload (`video_uploading`)
MAX_DESCRIPTION_LENGTH = 5000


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
    failed_at: datetime | None = None  # the time of the failure that is kept: it tells a request that came too late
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
                    failed_at=None,
                )
            case DetailsChanged():
                changed = replace(self, title=event.title, description=event.description)
            case ProcessingRestarted():
                changed = replace(
                    self,
                    status=VideoStatus.UPLOADED,
                    failure_reason=None,
                    failure_message=None,
                    failure_retryable=None,
                    failed_at=None,
                )
            case ProcessingFailed():
                changed = replace(
                    self,
                    status=VideoStatus.FAILED,
                    failure_reason=event.reason,
                    failure_message=event.message,
                    failure_retryable=event.retryable,
                    failed_at=event.at,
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

    def mark_failed(self, reason: str, message: str, at: datetime | None = None) -> Video:
        """`at` is the time of the event. The same failure again changes nothing, unless it is a later one (the
        processing was tried again and failed in the same way): then the time is kept, which `restart_processing`
        needs."""
        if self.status == VideoStatus.READY:
            raise InvalidTransition(f"the video {self.video_id} is ready and cannot fail")
        same = (self.failure_reason, self.failure_message) == (reason, message)
        later = at is not None and self.failed_at is not None and at > self.failed_at
        if self.status == VideoStatus.FAILED and same and not later:
            return self
        return self._record(ProcessingFailed(reason, message, retryable=reason in RETRYABLE_FAILURES, at=at))

    def restart_processing(self, requested_at: datetime | None = None) -> Video:
        """The processing is done again, at the request of the author (the service that processes decides whether it
        can be). Only a video that failed for a reason that can be helped goes back to being processed; anything else is
        left as it is, and asking twice is the same as asking once.

        A failure that is newer than the request is the failure of the try that the request started (the two events are
        on two topics and may be read in either order): the video stays failed, nothing is being processed."""
        if self.status != VideoStatus.FAILED or not self.failure_retryable:
            return self
        if requested_at is not None and self.failed_at is not None and self.failed_at > requested_at:
            return self
        return self._record(ProcessingRestarted())

    def change_details(self, actor: UUID, title: str, description: str) -> Video:
        """The author sets a new title and description, in any status of the video. The same text again changes nothing.

        A video without an author (its upload has not been read) is unknown to everybody, so the answer for it does not
        tell a video that exists from one that does not; for a video of somebody else it is `NotTheAuthor`.
        """
        if self.author_id is None:
            raise UnknownVideo(str(self.video_id))
        if actor != self.author_id:
            raise NotTheAuthor(str(self.video_id))
        title, description = title.strip(), description.strip()
        if not title or len(title) > MAX_TITLE_LENGTH:
            raise InvalidDetails("title", f"a title has 1 to {MAX_TITLE_LENGTH} characters")
        if any(unicodedata.category(character) == "Cc" for character in title):  # as at the upload
            raise InvalidDetails("title", "a title is one line, with no control characters")
        if len(description) > MAX_DESCRIPTION_LENGTH:
            raise InvalidDetails("description", f"a description has at most {MAX_DESCRIPTION_LENGTH} characters")
        if (title, description) == (self.title, self.description):
            return self
        return self._record(DetailsChanged(title, description))
