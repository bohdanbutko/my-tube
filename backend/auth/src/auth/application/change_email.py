from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from auth.application.errors import EmailAlreadyRegistered, InvalidCredentials
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.email import Email
from auth.domain.events import UserEmailChanged


class ChangeEmail:
    """A signed-in user sets a new email, and proves it is them with the password. `UserEmailChanged` is saved with the
    change (the outbox), so the services that keep the address learn it. The same address again changes nothing.

    The password is checked with no connection held (Argon2 is slow). The account is read again for the change: when
    the password changed meanwhile, the check was of one that is gone, and the change is refused."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, account_id: UUID, password: str, new_email: str) -> None:
        email = Email(new_email)  # invalid input stops here, before anything is read
        async with self._unit_of_work() as unit_of_work:
            checked = await unit_of_work.accounts.find_by_id(account_id)
        if checked is None or not await self._hasher.verify(checked.password_hash, password):
            raise InvalidCredentials
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_id(account_id)
            if account is None or account.password_hash != checked.password_hash:
                raise InvalidCredentials
            if account.email == email:
                return
            owner = await unit_of_work.accounts.find_by_email(email)
            if owner is not None:
                raise EmailAlreadyRegistered
            await unit_of_work.accounts.update(account.with_email(email))
            # the links that were asked for before went to the old address
            await unit_of_work.password_reset_tokens.end_all_of(account_id, self._now())
            unit_of_work.events.add(UserEmailChanged(account_id))
            await unit_of_work.commit()
