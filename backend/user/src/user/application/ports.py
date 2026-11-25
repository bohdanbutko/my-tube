from typing import Protocol, Self
from uuid import UUID

from user.domain.profile import Profile


class ProfileRepository(Protocol):
    async def find(self, user_id: UUID) -> Profile | None: ...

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
