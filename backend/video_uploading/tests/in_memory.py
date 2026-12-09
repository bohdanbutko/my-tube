"""In-memory implementations of the outbound ports (the rule for unit tests: no database, no mocks)."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Self
from uuid import UUID

from video_uploading.application.errors import StorageUnavailable, UploadNotFound
from video_uploading.application.limits import UploadLimits
from video_uploading.application.ports import SignedPart, UploadedPart
from video_uploading.domain.events import DomainEvent
from video_uploading.domain.upload import Upload, UploadStatus

NOW = datetime(2026, 10, 21, 12, 0, 0, tzinfo=UTC)
MiB = 1024 * 1024
LIMITS = UploadLimits(
    max_size=1024 * MiB,
    preferred_part_size=16 * MiB,
    content_types=frozenset({"video/mp4", "video/webm"}),
    max_parts_per_request=5,
    part_url_lifetime=timedelta(hours=1),
    max_open_uploads=3,
    max_uploads_per_day=5,
    max_retry_requests=2,
    retry_window=timedelta(days=1),
    open_upload_age=timedelta(days=1),
)


@dataclass
class InMemoryDatabase:
    """What is committed."""

    uploads: dict[UUID, Upload] = field(default_factory=dict)
    events: list[DomainEvent] = field(default_factory=list)


class InMemoryUploads:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, Upload] = {}
        self.deleted: list[UUID] = []

    async def add(self, upload: Upload) -> None:
        self.staged[upload.id] = upload

    async def find(self, video_id: UUID, lock: bool = False) -> Upload | None:
        return {**self._database.uploads, **self.staged}.get(video_id)

    async def update(self, upload: Upload) -> None:
        self.staged[upload.id] = upload

    async def count_by_author(
        self, author_id: UUID, since: datetime | None = None, status: UploadStatus | None = None
    ) -> int:
        return len(
            [
                upload
                for upload in self._database.uploads.values()
                if upload.author_id == author_id
                and (since is None or upload.created_at >= since)
                and (status is None or upload.status == status)
            ]
        )

    async def delete_unfinished_before(self, moment: datetime) -> int:
        old = [
            upload.id
            for upload in self._database.uploads.values()
            if upload.status != UploadStatus.CONFIRMED and upload.created_at < moment
        ]
        self.deleted.extend(old)
        return len(old)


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
        self.uploads = InMemoryUploads(database)
        self.events = InMemoryEvents()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        if self._commit_fails:
            raise ConnectionError("the database is gone")
        self._database.uploads.update(self.uploads.staged)
        for id in self.uploads.deleted:
            self._database.uploads.pop(id, None)
        self._database.events.extend(self.events.staged)


class FakeStorage:
    """Remembers what it was asked; `down` makes the calls that go over the network fail.

    Like S3, it forgets the upload when it is completed: the parts can no longer be listed, the object exists.
    """

    def __init__(self) -> None:
        self.started: list[tuple[str, str]] = []  # (key, content type)
        self.uploaded: list[UploadedPart] = []
        self.completed_with: list[list[UploadedPart]] = []
        self.objects: dict[str, int] = {}  # key -> size
        self.aborted: list[tuple[str, str]] = []  # (key, id of the storage upload)
        self.forgotten = False  # the storage no longer has the upload: it was aborted already, or expired
        self.entered: asyncio.Event | None = None  # a test may give an event, set when the completion begins
        self.hold: asyncio.Event | None = None  # a test may give an event the completion waits for
        self.down = False

    async def start_multipart_upload(self, key: str, content_type: str) -> str:
        if self.down:
            raise StorageUnavailable
        self.started.append((key, content_type))
        return f"storage-upload-{len(self.started)}"

    def sign_part(self, key: str, storage_upload_id: str, number: int, length: int, lifetime: timedelta) -> SignedPart:
        return SignedPart(
            number=number,
            url=f"https://storage.test/{key}?upload={storage_upload_id}&part={number}&length={length}",
            length=length,
        )

    async def uploaded_parts(self, key: str, storage_upload_id: str) -> list[UploadedPart]:
        if self.down:
            raise StorageUnavailable
        if key in self.objects:
            raise UploadNotFound
        return self.uploaded

    async def complete_multipart_upload(self, key: str, storage_upload_id: str, parts: list[UploadedPart]) -> None:
        if self.down:
            raise StorageUnavailable
        if key in self.objects:
            raise UploadNotFound
        if self.entered is not None:
            self.entered.set()
        if self.hold is not None:
            await self.hold.wait()
        self.completed_with.append(parts)
        self.objects[key] = sum(part.size for part in parts)

    async def abort_multipart_upload(self, key: str, storage_upload_id: str) -> None:
        if self.down:
            raise StorageUnavailable
        if self.forgotten:
            raise UploadNotFound
        self.aborted.append((key, storage_upload_id))

    async def object_size(self, key: str) -> int | None:
        if self.down:
            raise StorageUnavailable
        return self.objects.get(key)
