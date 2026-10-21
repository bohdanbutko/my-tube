"""In-memory implementations of the outbound ports (the rule for unit tests: no database, no mocks)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Self
from uuid import UUID

from video_uploading.application.errors import StorageUnavailable
from video_uploading.application.limits import UploadLimits
from video_uploading.application.ports import SignedPart, UploadedPart
from video_uploading.domain.upload import Upload

NOW = datetime(2026, 10, 21, 12, 0, 0, tzinfo=UTC)
MiB = 1024 * 1024
LIMITS = UploadLimits(
    max_size=1024 * MiB,
    preferred_part_size=16 * MiB,
    content_types=frozenset({"video/mp4", "video/webm"}),
    max_parts_per_request=5,
    part_url_lifetime=timedelta(hours=1),
)


@dataclass
class InMemoryDatabase:
    """What is committed."""

    uploads: dict[UUID, Upload] = field(default_factory=dict)


class InMemoryUploads:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, Upload] = {}

    async def add(self, upload: Upload) -> None:
        self.staged[upload.id] = upload

    async def find(self, video_id: UUID) -> Upload | None:
        return {**self._database.uploads, **self.staged}.get(video_id)


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.uploads = InMemoryUploads(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        self._database.uploads.update(self.uploads.staged)


class FakeStorage:
    """Remembers what it was asked; `down` makes the calls that go over the network fail."""

    def __init__(self) -> None:
        self.started: list[tuple[str, str]] = []  # (key, content type)
        self.uploaded: list[UploadedPart] = []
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
        return self.uploaded
