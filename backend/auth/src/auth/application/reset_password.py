from collections.abc import Callable
from datetime import datetime

from auth.application.errors import InvalidResetToken
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.password import Password
from auth.domain.secret import hash_secret


class ResetPassword:
    """Sets a new password for whoever holds a link that was emailed. The link is spent at the moment it is taken (one
    request wins when two come at once), and every session of the account ends, like after a change of the password.

    A link that does not work is refused before the password is hashed (Argon2 is slow, and a made-up link must not be
    a way to make the service work); the hashing is done with no connection held, and the link is spent after it."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, secret: str, new_password: str) -> None:
        new = Password(new_password)  # invalid input stops here, and the link is not spent by the mistake
        now = self._now()
        link = hash_secret(secret)
        async with self._unit_of_work() as unit_of_work:
            if not await unit_of_work.password_reset_tokens.is_usable(link, now):
                raise InvalidResetToken
        new_hash = await self._hasher.hash(new.value)
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.password_reset_tokens.use(link, now)
            account = await unit_of_work.accounts.find_by_id(token.account_id) if token else None
            if token is None or account is None:
                raise InvalidResetToken
            await unit_of_work.accounts.update(account.with_password_hash(new_hash))
            await unit_of_work.refresh_tokens.revoke_all_of(account.id, now)
            await unit_of_work.password_reset_tokens.end_all_of(account.id, now)  # the other links asked for before
            await unit_of_work.commit()
