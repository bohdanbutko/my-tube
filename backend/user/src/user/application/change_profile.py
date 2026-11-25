from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from user.application.ports import UnitOfWork
from user.domain.profile import Profile


class ChangeProfile:
    """A user sets the name and the bio of their own profile: the id is the one of the access token, there is no other
    way to name a profile here. A profile that is not there yet (the event of the sign-up is a moment behind) is made.
    Raises `InvalidProfile`; nothing is saved then."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime]) -> None:
        self._unit_of_work = unit_of_work
        self._now = now

    async def __call__(self, user_id: UUID, display_name: str, bio: str) -> Profile:
        async with self._unit_of_work() as work:
            profile = await work.profiles.find(user_id) or Profile.first(user_id, self._now())
            changed = profile.described(display_name, bio)
            await work.profiles.save(changed)
            await work.commit()
        return changed
