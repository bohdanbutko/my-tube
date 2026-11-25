from typing import Protocol, Self
from uuid import UUID

from notification.domain.video_record import VideoRecord


class EmailDirectory(Protocol):
    async def remember(self, user_id: UUID, email: str) -> None:
        """The address of a user; a second one for the same user replaces the first."""
        ...

    async def find(self, user_id: UUID) -> str | None: ...


class VideoRecords(Protocol):
    async def get(self, video_id: UUID) -> VideoRecord:
        """The record of a video, new when nothing is known; held until the unit of work ends, so two events of one
        video at the same moment do not overwrite each other."""
        ...

    async def save(self, record: VideoRecord) -> None: ...

    async def waiting_for(self, author_id: UUID) -> list[UUID]:
        """The videos of the author with a result that has not been told."""
        ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def emails(self) -> EmailDirectory: ...

    @property
    def videos(self) -> VideoRecords: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...


class Mailer(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...
