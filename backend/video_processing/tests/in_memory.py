"""In-memory implementations of the outbound ports (the rule for unit tests: no database, no mocks)."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from video_processing.application.errors import QueueUnavailable
from video_processing.domain.job import JobStatus, RawFile, TranscodingJob

NOW = datetime(2026, 10, 25, 12, 0, 0, tzinfo=UTC)
RAW = RawFile(bucket="raw-videos", key="a-video/source", content_type="video/mp4", size=40 * 1024 * 1024)


@dataclass
class InMemoryDatabase:
    """What is committed."""

    jobs: dict[UUID, TranscodingJob] = field(default_factory=dict)


class InMemoryJobs:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, TranscodingJob] = {}

    async def add_if_absent(self, job: TranscodingJob) -> TranscodingJob:
        known = {**self._database.jobs, **self.staged}.get(job.video_id)
        if known is not None:
            return known
        self.staged[job.video_id] = job
        return job

    async def mark_enqueued(self, video_id: UUID, at: datetime) -> None:
        job = {**self._database.jobs, **self.staged}[video_id]
        if job.enqueued_at is None:
            self.staged[video_id] = job.enqueued(at)


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase, commit_fails: bool = False) -> None:
        self._database = database
        self._commit_fails = commit_fails
        self.jobs = InMemoryJobs(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        if self._commit_fails:
            raise ConnectionError("the database is gone")
        self._database.jobs.update(self.jobs.staged)


class FakeQueue:
    """Remembers what was put in it; `down` makes it refuse."""

    def __init__(self) -> None:
        self.messages: list[UUID] = []
        self.down = False

    async def enqueue(self, video_id: UUID) -> None:
        if self.down:
            raise QueueUnavailable
        self.messages.append(video_id)


def processing(job: TranscodingJob) -> TranscodingJob:
    """The same job as a worker has taken it."""
    return replace(job, status=JobStatus.PROCESSING)
