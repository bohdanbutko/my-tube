"""The domain events of the `Video` aggregate: what happened to a video, as the catalog keeps it for ever (0040).

They are not the integration events of Kafka. `VideoReady` of `video_processing` is a contract between services; the
`VideoBecameReady` here is a record of the catalog, which it may change (with an upcaster for the old records).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from video_catalog.domain.player_data import PlayerData


@dataclass(frozen=True)
class UploadRegistered:
    author_id: UUID
    title: str
    description: str
    at: datetime


@dataclass(frozen=True)
class VideoBecameReady:
    player_data: PlayerData
    at: datetime


@dataclass(frozen=True)
class ProcessingFailed:
    reason: str
    message: str
    retryable: bool  # whether processing the video again could help (not when the file itself is the problem)
    at: datetime | None = (
        None  # the time of the event of `video_processing`; None for what was stored before it was kept
    )


@dataclass(frozen=True)
class ProcessingRestarted:
    """The author asked for a video that failed to be processed again, and it can be helped (0040, I-34): the video is
    being processed once more, and the failure is forgotten."""


@dataclass(frozen=True)
class DetailsChanged:
    """The author changed the title and the description (both are kept whole, as they are after the change)."""

    title: str
    description: str


type VideoEvent = UploadRegistered | VideoBecameReady | ProcessingFailed | ProcessingRestarted | DetailsChanged
