from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from auth.application.errors import InvalidCredentials
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.password import Password


class ChangePassword:
    """A signed-in user sets a new password, and proves it is them with the current one. All their sessions end: the
    refresh tokens are revoked, so whoever else holds one (a stolen one, an old device) is logged out.

    The current password is checked and the new one hashed with no connection held (Argon2 is slow). The account is
    read again for the change: when the password changed meanwhile, the check was of one that is gone, and the change
    is refused instead of writing over the newer one."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, account_id: UUID, current_password: str, new_password: str) -> None:
        new = Password(new_password)  # invalid input stops here, before anything is read
        async with self._unit_of_work() as unit_of_work:
            checked = await unit_of_work.accounts.find_by_id(account_id)
        if checked is None or not await self._hasher.verify(checked.password_hash, current_password):
            raise InvalidCredentials
        new_hash = await self._hasher.hash(new.value)
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_id(account_id)
            if account is None or account.password_hash != checked.password_hash:
                raise InvalidCredentials
            await unit_of_work.accounts.update(account.with_password_hash(new_hash))
            await unit_of_work.refresh_tokens.revoke_all_of(account_id, self._now())
            await unit_of_work.password_reset_tokens.end_all_of(account_id, self._now())  # a link asked for before
            await unit_of_work.commit()
