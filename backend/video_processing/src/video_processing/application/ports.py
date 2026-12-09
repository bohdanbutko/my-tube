from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol, Self
from uuid import UUID

from video_processing.domain.events import DomainEvent
from video_processing.domain.job import TranscodingJob


class JobRepository(Protocol):
    async def add_if_absent(self, job: TranscodingJob) -> TranscodingJob:
        """Saves the job, or, when the video has one already, gives that one back (the video id is the key)."""
        ...

    async def mark_enqueued(self, video_id: UUID, at: datetime) -> None:
        """Remembers that the queue took the job (the first time only)."""
        ...

    async def mark_requeued(self, video_id: UUID, at: datetime) -> None:
        """Remembers that the queue took the job again, whenever that was (the message of a next attempt, or one put
        in again because it was lost)."""
        ...

    async def queued_before(self, moment: datetime, limit: int) -> list[UUID]:
        """The videos of the jobs that are `queued` and that the queue has not taken since `moment` (a job it never
        took counts from its creation), the longest waiting first."""
        ...

    async def find(self, video_id: UUID, lock: bool = False) -> TranscodingJob | None:
        """`lock` holds the row until the end of the transaction: who asks next waits for this one."""
        ...

    async def update(self, job: TranscodingJob) -> None: ...


class Events(Protocol):
    """The events of the unit of work; they are saved together with its data (the outbox)."""

    def add(self, event: DomainEvent) -> None: ...


class JobQueue(Protocol):
    async def enqueue(self, video_id: UUID) -> None:
        """Puts the job of the video in the queue and returns when the queue has it. Raises `QueueUnavailable`."""
        ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def jobs(self) -> JobRepository: ...

    @property
    def events(self) -> Events: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...


@dataclass(frozen=True)
class MediaInfo:
    duration_seconds: float
    width: int
    height: int
    frame_rate: float = 0  # 0 when the file does not say; it is then not held against the limit


@dataclass(frozen=True)
class RenditionFile:
    """A rendition the toolkit made; the playlist is a path inside the output directory."""

    name: str
    width: int
    height: int
    bitrate: int
    playlist: str


@dataclass(frozen=True)
class Transcoded:
    """What the toolkit left in the output directory: paths inside it."""

    master_playlist: str
    preview: str
    renditions: tuple[RenditionFile, ...]


class MediaToolkit(Protocol):
    async def probe(self, path: Path) -> MediaInfo:
        """Raises `UnplayableMedia` when the file is not a video that can be processed."""
        ...

    async def transcode(self, source: Path, info: MediaInfo, output: Path) -> Transcoded:
        """Makes the HLS renditions and the preview in `output`. Raises `UnplayableMedia` when the file cannot be done.

        A cancelled task stops what it started (a process of ffmpeg, for one).
        """
        ...


class ObjectStorage(Protocol):
    async def download(self, bucket: str, key: str, to: Path) -> None:
        """Raises `ObjectNotFound` and `StorageUnavailable`."""
        ...

    async def upload_directory(self, bucket: str, prefix: str, directory: Path) -> None:
        """Puts every file of the directory (and below) under the prefix. Raises `StorageUnavailable`."""
        ...

    async def delete_prefix(self, bucket: str, prefix: str, keep: str | None = None) -> None:
        """Deletes every file under the prefix, except those under `keep`. Raises `StorageUnavailable`."""
        ...
