from datetime import timedelta
from uuid import UUID

import pytest
from in_memory import NOW, PASSWORD, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.change_email import ChangeEmail
from auth.application.change_password import ChangePassword
from auth.application.errors import InvalidCredentials
from auth.application.register_account import RegisterAccount
from auth.application.reset_password import ResetPassword
from auth.domain.password_reset_token import PasswordResetToken

NEW_PASSWORD = "a brand new password"


class WatchingHasher(FakePasswordHasher):
    """Remembers how many units of work were open (each holds a connection) every time it hashes or checks."""

    def __init__(self, database: InMemoryDatabase) -> None:
        super().__init__()
        self._database = database
        self.held: list[int] = []

    async def hash(self, password: str) -> str:
        self.held.append(self._database.open_units_of_work)
        return await super().hash(password)

    async def verify(self, password_hash: str, password: str) -> bool:
        self.held.append(self._database.open_units_of_work)
        return await super().verify(password_hash, password)


@pytest.mark.parametrize("what", ["register", "change-email", "change-password", "reset-password"])
async def test_no_connection_is_held_while_a_password_is_hashed_or_checked(database: InMemoryDatabase, what: str):
    """Argon2 is slow on purpose; a connection that waits for it is a connection nobody else can use."""
    ada = await RegisterAccount(lambda: InMemoryUnitOfWork(database), FakePasswordHasher(), lambda: NOW)(
        "ada@example.com", PASSWORD
    )
    token, secret = PasswordResetToken.issue(ada, NOW, timedelta(minutes=30))
    database.password_reset_tokens[token.id] = token
    hasher = WatchingHasher(database)

    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    calls = {
        "register": lambda: RegisterAccount(unit_of_work, hasher, lambda: NOW)("grace@example.com", PASSWORD),
        "change-email": lambda: ChangeEmail(unit_of_work, hasher, lambda: NOW)(ada, PASSWORD, "new@example.com"),
        "change-password": lambda: ChangePassword(unit_of_work, hasher, lambda: NOW)(ada, PASSWORD, NEW_PASSWORD),
        "reset-password": lambda: ResetPassword(unit_of_work, hasher, lambda: NOW)(secret, NEW_PASSWORD),
    }

    await calls[what]()

    assert hasher.held
    assert set(hasher.held) == {0}


class ChangesThePasswordWhileChecking(FakePasswordHasher):
    """Somebody else changes the password of the account while the check of the old one is on its way."""

    def __init__(self, database: InMemoryDatabase, account_id: UUID) -> None:
        super().__init__()
        self._database = database
        self._account_id = account_id

    async def verify(self, password_hash: str, password: str) -> bool:
        verified = await super().verify(password_hash, password)
        account = self._database.accounts[self._account_id]
        self._database.accounts[self._account_id] = account.with_password_hash("hash-of-another-password")
        return verified


@pytest.mark.parametrize("what", ["change-email", "change-password"])
async def test_a_password_that_changed_while_it_was_checked_refuses_the_change_and_is_not_written_over(
    database: InMemoryDatabase, what: str
):
    ada = await RegisterAccount(lambda: InMemoryUnitOfWork(database), FakePasswordHasher(), lambda: NOW)(
        "ada@example.com", PASSWORD
    )
    hasher = ChangesThePasswordWhileChecking(database, ada)

    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    change = {
        "change-email": lambda: ChangeEmail(unit_of_work, hasher, lambda: NOW)(ada, PASSWORD, "new@example.com"),
        "change-password": lambda: ChangePassword(unit_of_work, hasher, lambda: NOW)(ada, PASSWORD, NEW_PASSWORD),
    }[what]

    with pytest.raises(InvalidCredentials):
        await change()

    stored = database.accounts[ada]
    assert stored.password_hash == "hash-of-another-password"
    assert stored.email.value == "ada@example.com"


async def test_a_link_that_does_not_work_is_refused_before_the_password_is_hashed(database: InMemoryDatabase):
    from auth.application.errors import InvalidResetToken

    hasher = WatchingHasher(database)

    with pytest.raises(InvalidResetToken):
        await ResetPassword(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)("made-up link", NEW_PASSWORD)

    assert hasher.held == []  # nothing slow was done for a link nobody issued
