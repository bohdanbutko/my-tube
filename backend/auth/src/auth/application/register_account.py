from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid7

from auth.application.errors import EmailAlreadyRegistered
from auth.application.ports import PasswordHasher, UnitOfWork
from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.events import UserRegistered
from auth.domain.password import Password


class RegisterAccount:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork], hasher: PasswordHasher, now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._now = now

    async def __call__(self, email: str, password: str) -> UUID:
        email_address, plain_password = Email(email), Password(password)  # invalid input stops here
        async with self._unit_of_work() as unit_of_work:
            if await unit_of_work.accounts.find_by_email(email_address):
                raise EmailAlreadyRegistered
        # The connection is back in the pool before the slow hashing. Two sign-ups with the same email at the same
        # moment both pass the check above: the constraint of the database stops the second one.
        password_hash = await self._hasher.hash(plain_password.value)
        async with self._unit_of_work() as unit_of_work:
            account = Account(id=uuid7(), email=email_address, password_hash=password_hash, created_at=self._now())
            await unit_of_work.accounts.add(account)
            unit_of_work.events.add(UserRegistered(user_id=account.id))
            await unit_of_work.commit()
        return account.id
