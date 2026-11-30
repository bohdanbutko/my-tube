"""In-memory implementations of the ports of the application (unit tests use no database and no mail server)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from notification.application.ports import InboxEntry
from notification.domain.video_record import VideoRecord


@dataclass
class InMemoryDatabase:
    """What is committed."""

    videos: dict[UUID, VideoRecord] = field(default_factory=dict)
    inbox: list[InboxEntry] = field(default_factory=list)
    reset_emails: set[UUID] = field(default_factory=set)
    now: datetime = datetime(2026, 1, 1, tzinfo=UTC)  # what the clock of the database says when an entry is added
    added_at: dict[int, datetime] = field(default_factory=dict)  # when each entry was added


class InMemoryVideos:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, VideoRecord] = {}

    async def get(self, video_id: UUID) -> VideoRecord:
        return {**self._database.videos, **self.staged}.get(video_id) or VideoRecord(video_id)

    async def save(self, record: VideoRecord) -> None:
        self.staged[record.video_id] = record


class InMemoryInbox:
    """What the authors are told in the application: one list for every user, numbered as the real table numbers it."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: list[InboxEntry] = []

    async def add(self, user_id: UUID, video_id: UUID, kind: str, title: str, message: str | None) -> None:
        number = len(self._database.inbox) + len(self.staged) + 1
        self.staged.append(InboxEntry(number, user_id, video_id, kind, title, message))
        self._database.added_at[number] = self._database.now

    async def after(self, user_id: UUID, after_id: int, limit: int) -> list[InboxEntry]:
        every = [*self._database.inbox, *self.staged]
        return [e for e in every if e.user_id == user_id and e.id > after_id][:limit]

    async def latest_id(self, user_id: UUID) -> int:
        return max((e.id for e in self._database.inbox if e.user_id == user_id), default=0)

    async def delete_before(self, moment: datetime) -> int:
        old = [e for e in self._database.inbox if self._database.added_at[e.id] < moment]
        self._database.inbox[:] = [e for e in self._database.inbox if e not in old]
        return len(old)


class InMemoryResetEmails:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: set[UUID] = set()

    async def first_time(self, event_id: UUID) -> bool:
        if event_id in self._database.reset_emails | self.staged:
            return False
        self.staged.add(event_id)
        return True


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.videos = InMemoryVideos(database)
        self.inbox = InMemoryInbox(database)
        self.reset_emails = InMemoryResetEmails(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        self._database.videos.update(self.videos.staged)
        self._database.inbox.extend(self.inbox.staged)
        self._database.reset_emails.update(self.reset_emails.staged)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


class RecordingMailer:
    def __init__(self) -> None:
        self.sent: list[Mail] = []
        self.down = False

    async def send(self, to: str, subject: str, body: str) -> None:
        if self.down:
            raise ConnectionError("the mail server is down")
        self.sent.append(Mail(to, subject, body))


class FakeAuthorEmails:
    """What `auth` knows (the real one is an `AuthClient`)."""

    def __init__(self, emails: dict[UUID, str] | None = None) -> None:
        self.emails = emails or {}
        self.down = False

    async def email_of(self, user_id: UUID) -> str | None:
        if self.down:
            raise ConnectionError("auth is down")
        return self.emails.get(user_id)
