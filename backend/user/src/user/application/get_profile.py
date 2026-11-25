from collections.abc import Callable
from uuid import UUID

from user.application.ports import UnitOfWork
from user.domain.profile import Profile


class GetProfile:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, user_id: UUID) -> Profile | None:
        async with self._unit_of_work() as work:
            return await work.profiles.find(user_id)
