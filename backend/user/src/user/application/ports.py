from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol, Self
from uuid import UUID

from user.domain.profile import Profile


class ProfileRepository(Protocol):
    async def find(self, user_id: UUID, lock: bool = False) -> Profile | None:
        """`lock`: the row is held until the end of the transaction, for a change that depends on what is read."""
        ...

    async def add_if_absent(self, profile: Profile) -> None:
        """Saves a new profile; one that is there already (the same event twice) is left as it is."""
        ...

    async def save(self, profile: Profile) -> None:
        """Saves a profile that is there already, or makes it."""
        ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def profiles(self) -> ProfileRepository: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exception) -> None: ...
    async def commit(self) -> None: ...


@dataclass(frozen=True)
class SignedUpload:
    """What the browser needs to send a file to the storage: a URL that works for one file, and the headers to send."""

    url: str
    headers: dict[str, str]
    lifetime: timedelta


class AvatarStorage(Protocol):
    def sign_upload(self, key: str, content_type: str, size: int, lifetime: timedelta) -> SignedUpload:
        """A URL for the browser to PUT one object to: the key, the type, and the exact length are part of the
        signature, so the storage refuses anything else."""
        ...

    async def object_size(self, key: str) -> int | None:
        """The size of the object, None when there is none. Raises `StorageUnavailable`."""
        ...

    async def copy(self, source: str, target: str) -> None:
        """Copies the object inside the storage. Raises `StorageUnavailable`."""
        ...

    async def delete(self, key: str) -> None:
        """Deletes the object; one that is not there is not an error. Raises `StorageUnavailable`."""
        ...
