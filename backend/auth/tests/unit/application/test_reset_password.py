from datetime import timedelta

import pytest
from in_memory import NOW, PASSWORD, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.errors import InvalidCredentials, InvalidResetToken
from auth.application.login import Login
from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset
from auth.application.reset_password import ResetPassword
from auth.domain.errors import InvalidPassword
from auth.domain.events import PasswordResetRequested

NEW_PASSWORD = "a brand new password"
LIFETIME = timedelta(minutes=30)


@pytest.fixture
def reset_password(database: InMemoryDatabase, hasher: FakePasswordHasher) -> ResetPassword:
    return ResetPassword(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)


@pytest.fixture
async def secret(register_account: RegisterAccount, database: InMemoryDatabase) -> str:
    """The secret of a reset link that Ada asked for."""
    await register_account("ada@example.com", PASSWORD)
    await RequestPasswordReset(lambda: InMemoryUnitOfWork(database), lambda: NOW, LIFETIME, "http://x/reset")(
        "ada@example.com"
    )
    (event,) = [e for e in database.events if isinstance(e, PasswordResetRequested)]
    return event.reset_link.split("token=")[1]


async def test_the_link_sets_a_new_password_and_ends_every_session(
    reset_password: ResetPassword, login: Login, database: InMemoryDatabase, secret: str
):
    await login("ada@example.com", PASSWORD)  # a session that somebody else may hold

    await reset_password(secret, NEW_PASSWORD)

    assert await login("ada@example.com", NEW_PASSWORD)
    with pytest.raises(InvalidCredentials):
        await login("ada@example.com", PASSWORD)
    sessions = [t for t in database.refresh_tokens.values() if t.revoked_at is None]
    assert len(sessions) == 1  # only the login of the line before, with the new password


async def test_a_link_works_once(reset_password: ResetPassword, secret: str):
    await reset_password(secret, NEW_PASSWORD)

    with pytest.raises(InvalidResetToken):
        await reset_password(secret, "another new password")


async def test_a_link_does_not_work_after_it_expired(
    database: InMemoryDatabase, hasher: FakePasswordHasher, secret: str
):
    later = ResetPassword(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW + LIFETIME)

    with pytest.raises(InvalidResetToken):
        await later(secret, NEW_PASSWORD)


@pytest.mark.parametrize("secret_", ["", "garbage", "x" * 43])
async def test_a_link_nobody_issued_does_not_work(reset_password: ResetPassword, secret, secret_: str):
    with pytest.raises(InvalidResetToken):
        await reset_password(secret_, NEW_PASSWORD)


async def test_a_new_password_that_is_not_valid_is_refused_and_the_link_still_works(
    reset_password: ResetPassword, login: Login, secret: str
):
    with pytest.raises(InvalidPassword):
        await reset_password(secret, "short")

    await reset_password(secret, NEW_PASSWORD)  # the link was not spent by the mistake
    assert await login("ada@example.com", NEW_PASSWORD)
