from collections.abc import Callable
from datetime import datetime

from auth.application.errors import InvalidResetToken
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.password import Password
from auth.domain.refresh_token import hash_secret


class ResetPassword:
    """Sets a new password for whoever holds a link that was emailed. The link is spent at the moment it is taken (one
    request wins when two come at once), and every session of the account ends, like after a change of the password."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, secret: str, new_password: str) -> None:
        new = Password(new_password)  # invalid input stops here, and the link is not spent by the mistake
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.password_reset_tokens.use(hash_secret(secret), now)
            account = await unit_of_work.accounts.find_by_id(token.account_id) if token else None
            if token is None or account is None:
                raise InvalidResetToken
            await unit_of_work.accounts.update(account.with_password_hash(await self._hasher.hash(new.value)))
            await unit_of_work.refresh_tokens.revoke_all_of(account.id, now)
            await unit_of_work.commit()
