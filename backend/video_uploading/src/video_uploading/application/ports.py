from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol, Self
from uuid import UUID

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


class ObjectStorage(Protocol):
    async def start_multipart_upload(self, key: str, content_type: str) -> str:
        """Starts a multipart upload of the object and returns the id the storage gave it."""
        ...

    def sign_part(self, key: str, storage_upload_id: str, number: int, length: int, lifetime: timedelta) -> SignedPart:
        """A URL to `PUT` a part to. It is made on this side, without calling the storage."""
        ...

    async def uploaded_parts(self, key: str, storage_upload_id: str) -> list[UploadedPart]:
        """The parts the storage has, in the order of their numbers: the source of truth about the progress."""
        ...


class UploadRepository(Protocol):
    async def add(self, upload: Upload) -> None: ...
    async def find(self, video_id: UUID) -> Upload | None: ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def uploads(self) -> UploadRepository: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...
