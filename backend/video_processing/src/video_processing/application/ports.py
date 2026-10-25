from datetime import datetime
from typing import Protocol, Self
from uuid import UUID

from video_processing.domain.job import TranscodingJob


class JobRepository(Protocol):
    async def add_if_absent(self, job: TranscodingJob) -> TranscodingJob:
        """Saves the job, or, when the video has one already, gives that one back (the video id is the key)."""
        ...

    async def mark_enqueued(self, video_id: UUID, at: datetime) -> None:
        """Remembers that the queue took the job (the first time only)."""
        ...


class JobQueue(Protocol):
    async def enqueue(self, video_id: UUID) -> None:
        """Puts the job of the video in the queue and returns when the queue has it. Raises `QueueUnavailable`."""
        ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def jobs(self) -> JobRepository: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...
