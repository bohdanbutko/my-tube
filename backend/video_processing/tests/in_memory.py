"""In-memory implementations of the outbound ports (the rule for unit tests: no database, no mocks)."""

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Self
from uuid import UUID

from video_processing.application.errors import ObjectNotFound, QueueUnavailable, StorageUnavailable, UnplayableMedia
from video_processing.application.ports import MediaInfo, RenditionFile, Transcoded
from video_processing.domain.events import DomainEvent
from video_processing.domain.job import JobStatus, RawFile, TranscodingJob

NOW = datetime(2026, 10, 25, 12, 0, 0, tzinfo=UTC)
RAW = RawFile(bucket="raw-videos", key="a-video/source", content_type="video/mp4", size=40 * 1024 * 1024)


@dataclass
class InMemoryDatabase:
    """What is committed."""

    jobs: dict[UUID, TranscodingJob] = field(default_factory=dict)
    events: list[DomainEvent] = field(default_factory=list)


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

    async def mark_requeued(self, video_id: UUID, at: datetime) -> None:
        self.staged[video_id] = {**self._database.jobs, **self.staged}[video_id].enqueued(at)

    async def queued_before(self, moment: datetime, limit: int) -> list[UUID]:
        every = {**self._database.jobs, **self.staged}.values()
        stale = [j for j in every if j.status == JobStatus.QUEUED and (j.enqueued_at or j.created_at) < moment]
        return [j.video_id for j in sorted(stale, key=lambda j: j.enqueued_at or j.created_at)[:limit]]

    async def find(self, video_id: UUID, lock: bool = False) -> TranscodingJob | None:
        return {**self._database.jobs, **self.staged}.get(video_id)

    async def update(self, job: TranscodingJob) -> None:
        self.staged[job.video_id] = job


class InMemoryEvents:
    def __init__(self) -> None:
        self.staged: list[DomainEvent] = []

    def add(self, event: DomainEvent) -> None:
        self.staged.append(event)


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase, commit_fails: bool = False) -> None:
        self._database = database
        self._commit_fails = commit_fails
        self.jobs = InMemoryJobs(database)
        self.events = InMemoryEvents()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        if self._commit_fails:
            raise ConnectionError("the database is gone")
        self._database.jobs.update(self.jobs.staged)
        self._database.events.extend(self.events.staged)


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


# --- the worker (E5-S2…S4)


def units_of_work(database: InMemoryDatabase, *failing: bool) -> Iterator[InMemoryUnitOfWork]:
    """The units of work a use case asks for, one after another; `failing` says which of them fail on commit
    (the ones after the list are fine)."""
    for fails in failing:
        yield InMemoryUnitOfWork(database, commit_fails=fails)
    while True:
        yield InMemoryUnitOfWork(database)


class FakeStorage:
    """The raw files are in `objects` (by bucket and key); what is uploaded is in `uploaded`. `down` refuses."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.uploaded: dict[tuple[str, str], bytes] = {}  # by bucket and key
        self.down = False
        self.delete_fails = False  # only the removal of files is refused
        self.work_dirs: list[Path] = []  # where the files were put, to look at afterwards

    async def download(self, bucket: str, key: str, to: Path) -> None:
        if self.down:
            raise StorageUnavailable
        if (bucket, key) not in self.objects:
            raise ObjectNotFound
        to.write_bytes(self.objects[(bucket, key)])
        self.work_dirs.append(to.parent)

    async def delete_prefix(self, bucket: str, prefix: str, keep: str | None = None) -> None:
        if self.down or self.delete_fails:
            raise StorageUnavailable
        for stored in [s for s in self.uploaded if s[0] == bucket and s[1].startswith(prefix)]:
            if keep is None or not stored[1].startswith(keep):
                del self.uploaded[stored]

    async def upload_directory(self, bucket: str, prefix: str, directory: Path) -> None:
        if self.down:
            raise StorageUnavailable
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                self.uploaded[(bucket, prefix + path.relative_to(directory).as_posix())] = path.read_bytes()


INFO = MediaInfo(duration_seconds=12.5, width=1920, height=1080)


class FakeMedia:
    """Looks at a file and makes the files of the renditions; what it should do is set from outside."""

    def __init__(self) -> None:
        self.info: MediaInfo | UnplayableMedia = INFO
        self.transcode_fails: UnplayableMedia | None = None
        self.probed = 0
        self.transcoded = 0
        self.entered = None  # an asyncio.Event a test may give, set when the transcoding begins
        self.hold = None  # an asyncio.Event a test may give: the transcoding waits for it

    async def probe(self, path: Path) -> MediaInfo:
        self.probed += 1
        if isinstance(self.info, UnplayableMedia):
            raise self.info
        return self.info

    async def transcode(self, source: Path, info: MediaInfo, output: Path) -> Transcoded:
        self.transcoded += 1
        if self.entered is not None:
            self.entered.set()
        if self.hold is not None:
            await self.hold.wait()
        if self.transcode_fails is not None:
            raise self.transcode_fails
        (output / "hls" / "720p").mkdir(parents=True)
        (output / "hls" / "master.m3u8").write_text("#EXTM3U master")
        (output / "hls" / "720p" / "index.m3u8").write_text("#EXTM3U 720p")
        (output / "hls" / "720p" / "000.ts").write_bytes(b"segment")
        (output / "preview.jpg").write_bytes(b"jpeg")
        return Transcoded(
            master_playlist="hls/master.m3u8",
            preview="preview.jpg",
            renditions=(RenditionFile("720p", 1280, 720, 2_800_000, "hls/720p/index.m3u8"),),
        )
