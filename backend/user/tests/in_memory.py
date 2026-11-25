"""In-memory implementations of the ports of the application (unit tests use no database)."""

from dataclasses import dataclass, field
from typing import Self
from uuid import UUID

from user.domain.profile import Profile


@dataclass
class InMemoryDatabase:
    """What is committed."""

    profiles: dict[UUID, Profile] = field(default_factory=dict)


class InMemoryProfiles:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict[UUID, Profile] = {}

    async def find(self, user_id: UUID) -> Profile | None:
        return {**self._database.profiles, **self.staged}.get(user_id)

    async def add_if_absent(self, profile: Profile) -> None:
        if await self.find(profile.user_id) is None:
            self.staged[profile.user_id] = profile

    async def save(self, profile: Profile) -> None:
        self.staged[profile.user_id] = profile


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.profiles = InMemoryProfiles(database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        return None

    async def commit(self) -> None:
        self._database.profiles.update(self.profiles.staged)
