"""In-memory implementations of the ports of the application (unit tests use no database and no mail server)."""

from dataclasses import dataclass, field
from typing import Self
from uuid import UUID

from notification.domain.video_record import VideoRecord


@dataclass
class InMemoryDatabase:
    """What is committed."""

    emails: dict[UUID, str] = field(default_factory=dict)
    videos: dict[UUID, VideoRecord] = field(default_factory=dict)


class InMemoryEmails:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, str] = {}

    async def remember(self, user_id: UUID, email: str) -> None:
        self.staged[user_id] = email

    async def find(self, user_id: UUID) -> str | None:
        return {**self._database.emails, **self.staged}.get(user_id)


class InMemoryVideos:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, VideoRecord] = {}

    async def get(self, video_id: UUID) -> VideoRecord:
        return {**self._database.videos, **self.staged}.get(video_id) or VideoRecord(video_id)

    async def save(self, record: VideoRecord) -> None:
        self.staged[record.video_id] = record

    async def waiting_for(self, author_id: UUID) -> list[UUID]:
        every = {**self._database.videos, **self.staged}
        return [r.video_id for r in every.values() if r.author_id == author_id and r.waits_for_a_message()]


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.emails = InMemoryEmails(database)
        self.videos = InMemoryVideos(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        self._database.emails.update(self.emails.staged)
        self._database.videos.update(self.videos.staged)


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
