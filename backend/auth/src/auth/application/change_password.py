from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from auth.application.errors import InvalidCredentials
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.password import Password


class ChangePassword:
    """A signed-in user sets a new password, and proves it is them with the current one. All their sessions end: the
    refresh tokens are revoked, so whoever else holds one (a stolen one, an old device) is logged out."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, account_id: UUID, current_password: str, new_password: str) -> None:
        new = Password(new_password)  # invalid input stops here, before anything is read
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_id(account_id)
            if account is None or not await self._hasher.verify(account.password_hash, current_password):
                raise InvalidCredentials
            await unit_of_work.accounts.update(account.with_password_hash(await self._hasher.hash(new.value)))
            await unit_of_work.refresh_tokens.revoke_all_of(account_id, self._now())
            await unit_of_work.commit()
