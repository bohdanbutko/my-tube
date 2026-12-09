"""In-memory implementations of the ports of the application (unit tests use no database)."""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Self
from uuid import UUID

from user.application.errors import StorageUnavailable
from user.application.ports import SignedUpload
from user.domain.profile import Profile


@dataclass
class InMemoryDatabase:
    """What is committed."""

    profiles: dict[UUID, Profile] = field(default_factory=dict)


class InMemoryProfiles:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, Profile] = {}

    async def find(self, user_id: UUID, lock: bool = False) -> Profile | None:
        return {**self._database.profiles, **self.staged}.get(user_id)

    async def add_if_absent(self, profile: Profile) -> None:
        if await self.find(profile.user_id) is None:
            self.staged[profile.user_id] = profile

    async def save(self, profile: Profile) -> None:
        self.staged[profile.user_id] = profile


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase, commit_fails: bool = False) -> None:
        self._database = database
        self._commit_fails = commit_fails
        self.profiles = InMemoryProfiles(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        if self._commit_fails:
            raise ConnectionError("the database is gone")
        self._database.profiles.update(self.profiles.staged)


class InMemoryAvatarStorage:
    """The storage of the pictures: it signs for any key and holds the sizes of the objects a test "uploaded"."""

    def __init__(self) -> None:
        self.objects: dict[str, int] = {}
        self.down = False
        self.delete_fails = False

    def sign_upload(self, key: str, content_type: str, size: int, lifetime: timedelta) -> SignedUpload:
        return SignedUpload(f"https://storage.test/avatars/{key}", {"Content-Type": content_type}, lifetime)

    async def object_size(self, key: str) -> int | None:
        if self.down:
            raise StorageUnavailable
        return self.objects.get(key)

    async def copy(self, source: str, target: str) -> None:
        if self.down:
            raise StorageUnavailable
        self.objects[target] = self.objects[source]

    async def delete(self, key: str) -> None:
        if self.down or self.delete_fails:
            raise StorageUnavailable
        self.objects.pop(key, None)
