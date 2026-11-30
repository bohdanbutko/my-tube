from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, Self
from uuid import UUID

from notification.domain.video_record import VideoRecord


class AuthorEmails(Protocol):
    async def email_of(self, user_id: UUID) -> str | None:
        """The address of a user, asked of `auth` (0045); None when there is no such account. An error when `auth`
        cannot be asked: the event is delivered again."""
        ...


class VideoRecords(Protocol):
    async def get(self, video_id: UUID) -> VideoRecord:
        """The record of a video, new when nothing is known; held until the unit of work ends, so two events of one
        video at the same moment do not overwrite each other."""
        ...

    async def save(self, record: VideoRecord) -> None: ...


@dataclass(frozen=True)
class InboxEntry:
    """Something an author is told in the application. The numbers go up for ever: a client that saw the entry with
    number N asks for what comes after N."""

    id: int
    user_id: UUID
    video_id: UUID
    kind: str  # video_ready | video_failed
    title: str
    message: str | None  # the reason in words, for a failure


class InboxReader(Protocol):
    async def after(self, user_id: UUID, after_id: int, limit: int) -> list[InboxEntry]:
        """The entries of the user with a number greater than `after_id`, oldest first."""
        ...

    async def latest_id(self, user_id: UUID) -> int:
        """The number of the last entry of the user, 0 when there is none."""
        ...


class Inbox(InboxReader, Protocol):
    async def add(self, user_id: UUID, video_id: UUID, kind: str, title: str, message: str | None) -> None:
        """Adds an entry and, when the transaction is committed, wakes the streams of every process."""
        ...

    async def delete_before(self, moment: datetime) -> int:
        """Deletes the entries added before `moment`, of every user; how many."""
        ...


class PasswordResetEmails(Protocol):
    async def first_time(self, event_id: UUID) -> bool:
        """Writes down that the email of this event is being sent; False when it was written down before (the event is
        delivered again). In the transaction of the unit of work: when it is rolled back the note is gone too."""
        ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def videos(self) -> VideoRecords: ...

    @property
    def inbox(self) -> Inbox: ...

    @property
    def reset_emails(self) -> PasswordResetEmails: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...


class Mailer(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...
