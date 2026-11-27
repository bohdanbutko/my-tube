from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, Self
from uuid import UUID

from video_uploading.domain.events import DomainEvent
from video_uploading.domain.upload import Upload


@dataclass(frozen=True)
class SignedPart:
    number: int
    url: str
    length: int  # the length the URL was made for; the storage refuses any other


@dataclass(frozen=True)
class UploadedPart:
    number: int
    size: int
    etag: str  # what the storage calls the part; finishing the upload names the parts by it


class ObjectStorage(Protocol):
    async def start_multipart_upload(self, key: str, content_type: str) -> str:
        """Starts a multipart upload of the object and returns the id the storage gave it."""
        ...

    def sign_part(self, key: str, storage_upload_id: str, number: int, length: int, lifetime: timedelta) -> SignedPart:
        """A URL to `PUT` a part to. It is made on this side, without calling the storage."""
        ...

    async def uploaded_parts(self, key: str, storage_upload_id: str) -> list[UploadedPart]:
        """The parts the storage has, in the order of their numbers: the source of truth about the progress.

        Raises `UploadNotFound` when the storage no longer has the upload (it was finished, aborted, or expired).
        """
        ...

    async def complete_multipart_upload(self, key: str, storage_upload_id: str, parts: list[UploadedPart]) -> None:
        """Makes the object of the parts. Raises `UploadNotFound` when the storage no longer has the upload."""
        ...

    async def object_size(self, key: str) -> int | None:
        """The size of the object, or None when there is no such object."""
        ...


class UploadRepository(Protocol):
    async def add(self, upload: Upload) -> None: ...
    async def find(self, video_id: UUID, lock: bool = False) -> Upload | None:
        """`lock` holds the row until the end of the transaction: who asks next waits for this one."""
        ...

    async def update(self, upload: Upload) -> None:
        """Saves the status of an upload that exists (the only thing about an upload that changes)."""
        ...

    async def delete_started_before(self, moment: datetime) -> int:
        """Deletes the uploads that are still `started` and were made before the moment; returns how many."""
        ...


class Events(Protocol):
    """The events of the unit of work; they are saved together with its data (the outbox)."""

    def add(self, event: DomainEvent) -> None: ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def uploads(self) -> UploadRepository: ...

    @property
    def events(self) -> Events: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...
