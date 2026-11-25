from collections.abc import Callable
from uuid import UUID

from auth.application.errors import EmailAlreadyRegistered, InvalidCredentials
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.email import Email
from auth.domain.events import UserEmailChanged


class ChangeEmail:
    """A signed-in user sets a new email, and proves it is them with the password. `UserEmailChanged` is saved with the
    change (the outbox), so the services that keep the address learn it. The same address again changes nothing."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher):
        self._unit_of_work = unit_of_work
        self._hasher = hasher

    async def __call__(self, account_id: UUID, password: str, new_email: str) -> None:
        email = Email(new_email)  # invalid input stops here, before anything is read
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_id(account_id)
            if account is None or not await self._hasher.verify(account.password_hash, password):
                raise InvalidCredentials
            if account.email == email:
                return
            owner = await unit_of_work.accounts.find_by_email(email)
            if owner is not None:
                raise EmailAlreadyRegistered
            await unit_of_work.accounts.update(account.with_email(email))
            unit_of_work.events.add(UserEmailChanged(account_id, email))
            await unit_of_work.commit()
