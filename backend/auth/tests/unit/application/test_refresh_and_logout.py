from datetime import timedelta

import pytest
from in_memory import NOW, REFRESH_LIFETIME, FakeAccessTokens, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.errors import InvalidRefreshToken
from auth.application.login import Login, LoginResult
from auth.application.logout import Logout
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount

PASSWORD = "correct horse battery"


@pytest.fixture
async def session(register_account: RegisterAccount, login: Login) -> LoginResult:
    await register_account("ada@example.com", PASSWORD)
    return await login("ada@example.com", PASSWORD)


def refresh_at(database: InMemoryDatabase, moment) -> RefreshAccessToken:
    return RefreshAccessToken(lambda: InMemoryUnitOfWork(database), FakeAccessTokens(), lambda: moment)


def logout_at(database: InMemoryDatabase, moment) -> Logout:
    return Logout(lambda: InMemoryUnitOfWork(database), lambda: moment)


async def test_a_refresh_token_gives_a_new_access_token_of_its_account(
    session: LoginResult, database: InMemoryDatabase
):
    (stored,) = database.refresh_tokens.values()

    access_token = await refresh_at(database, NOW)(session.refresh_token)

    assert access_token.value == f"access-token-of-{stored.account_id}"


async def test_a_token_that_is_unknown_or_expired_is_refused_but_one_that_is_about_to_expire_is_not(
    session: LoginResult, database: InMemoryDatabase
):
    last_moment = NOW + REFRESH_LIFETIME - timedelta(seconds=1)

    await refresh_at(database, last_moment)(session.refresh_token)  # still fine
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW + REFRESH_LIFETIME)(session.refresh_token)
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW)("a-secret-nobody-was-given")


async def test_after_a_logout_the_refresh_token_no_longer_works(session: LoginResult, database: InMemoryDatabase):
    await logout_at(database, NOW)(session.refresh_token)

    (stored,) = database.refresh_tokens.values()
    assert stored.revoked_at == NOW
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW)(session.refresh_token)


async def test_logging_out_twice_or_with_a_token_that_is_unknown_changes_nothing_and_is_no_error(
    session: LoginResult, database: InMemoryDatabase
):
    await logout_at(database, NOW)(session.refresh_token)
    later = NOW + timedelta(hours=1)

    await logout_at(database, later)(session.refresh_token)
    await logout_at(database, later)("a-secret-nobody-was-given")

    (stored,) = database.refresh_tokens.values()
    assert stored.revoked_at == NOW  # the first logout stays the moment of the revocation
