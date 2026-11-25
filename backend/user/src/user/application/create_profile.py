from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from user.application.ports import UnitOfWork
from user.domain.profile import Profile


class CreateProfile:
    """A user has signed up (the event of `auth`): they get a first profile; the same event again changes nothing."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime]) -> None:
        self._unit_of_work = unit_of_work
        self._now = now

    async def __call__(self, user_id: UUID) -> None:
        async with self._unit_of_work() as work:
            await work.profiles.add_if_absent(Profile.first(user_id, self._now()))
            await work.commit()
