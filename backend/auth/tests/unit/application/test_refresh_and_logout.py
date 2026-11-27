from datetime import timedelta

import pytest
from in_memory import (
    NOW,
    PASSWORD,
    REFRESH_GRACE,
    REFRESH_LIFETIME,
    FakeAccessTokens,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)

from auth.application.errors import InvalidRefreshToken
from auth.application.login import Login, TokenPair
from auth.application.logout import Logout
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount
from auth.domain.secret import hash_secret


@pytest.fixture
async def session(register_account: RegisterAccount, login: Login) -> TokenPair:
    await register_account("ada@example.com", PASSWORD)
    return await login("ada@example.com", PASSWORD)


def refresh_at(database: InMemoryDatabase, moment) -> RefreshAccessToken:
    unit_of_work = lambda: InMemoryUnitOfWork(database)  # noqa: E731
    return RefreshAccessToken(unit_of_work, FakeAccessTokens(), lambda: moment, REFRESH_LIFETIME, REFRESH_GRACE)


def logout_at(database: InMemoryDatabase, moment) -> Logout:
    return Logout(lambda: InMemoryUnitOfWork(database), lambda: moment)


async def test_a_refresh_token_gives_a_new_access_token_of_its_account(session: TokenPair, database: InMemoryDatabase):
    (stored,) = database.refresh_tokens.values()

    renewed = await refresh_at(database, NOW)(session.refresh_token)

    assert renewed.access_token.value == f"access-token-of-{stored.account_id}"


async def test_a_token_that_is_unknown_or_expired_is_refused_but_one_that_is_about_to_expire_is_not(
    session: TokenPair, database: InMemoryDatabase
):
    last_moment = NOW + REFRESH_LIFETIME - timedelta(seconds=1)

    await refresh_at(database, last_moment)(session.refresh_token)  # still fine
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW + REFRESH_LIFETIME)(session.refresh_token)
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW)("a-secret-nobody-was-given")


async def test_after_a_logout_the_refresh_token_no_longer_works(session: TokenPair, database: InMemoryDatabase):
    await logout_at(database, NOW)(session.refresh_token)

    (stored,) = database.refresh_tokens.values()
    assert stored.revoked_at == NOW
    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW)(session.refresh_token)


async def test_logging_out_twice_or_with_a_token_that_is_unknown_changes_nothing_and_is_no_error(
    session: TokenPair, database: InMemoryDatabase
):
    await logout_at(database, NOW)(session.refresh_token)
    later = NOW + timedelta(hours=1)

    await logout_at(database, later)(session.refresh_token)
    await logout_at(database, later)("a-secret-nobody-was-given")

    (stored,) = database.refresh_tokens.values()
    assert stored.revoked_at == NOW  # the first logout stays the moment of the revocation


async def test_a_refresh_replaces_the_refresh_token_with_a_new_one_and_the_old_one_stops_working(
    session: TokenPair, database: InMemoryDatabase
):
    later = NOW + timedelta(days=1)

    renewed = await refresh_at(database, later)(session.refresh_token)

    assert renewed.refresh_token != session.refresh_token
    by_hash = {token.token_hash: token for token in database.refresh_tokens.values()}
    assert by_hash[hash_secret(session.refresh_token)].revoked_at == later
    new = by_hash[hash_secret(renewed.refresh_token)]
    assert (new.revoked_at, new.expires_at) == (None, later + REFRESH_LIFETIME)
    await refresh_at(database, later)(renewed.refresh_token)  # the new one works


async def test_using_an_old_refresh_token_again_is_taken_for_theft_and_ends_every_session_of_the_account(
    session: TokenPair, login: Login, database: InMemoryDatabase
):
    other_device = await login("ada@example.com", PASSWORD)
    renewed = await refresh_at(database, NOW)(session.refresh_token)
    later = NOW + REFRESH_GRACE

    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, later)(session.refresh_token)  # the old one comes back

    assert all(token.revoked_at is not None for token in database.refresh_tokens.values())
    for secret in (renewed.refresh_token, other_device.refresh_token):
        with pytest.raises(InvalidRefreshToken):
            await refresh_at(database, later)(secret)


async def test_a_theft_on_one_account_leaves_the_sessions_of_the_others(
    session: TokenPair, register_account: RegisterAccount, login: Login, database: InMemoryDatabase
):
    await register_account("grace@example.com", PASSWORD)
    grace = await login("grace@example.com", PASSWORD)
    await refresh_at(database, NOW)(session.refresh_token)
    later = NOW + REFRESH_GRACE

    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, later)(session.refresh_token)

    await refresh_at(database, later)(grace.refresh_token)


async def test_the_old_token_again_within_the_grace_is_a_retry_of_a_second_tab_and_not_a_theft(
    session: TokenPair, login: Login, database: InMemoryDatabase
):
    other_device = await login("ada@example.com", PASSWORD)
    first_tab = await refresh_at(database, NOW)(session.refresh_token)
    just_after = NOW + REFRESH_GRACE - timedelta(seconds=1)

    second_tab = await refresh_at(database, just_after)(session.refresh_token)  # the same cookie, a moment later

    assert second_tab.refresh_token not in (first_tab.refresh_token, session.refresh_token)
    for secret in (first_tab.refresh_token, second_tab.refresh_token, other_device.refresh_token):
        await refresh_at(database, just_after)(secret)  # nobody was signed out


@pytest.mark.parametrize("how", ["logout", "everything-revoked"])
async def test_a_token_that_was_revoked_for_another_reason_is_no_retry_even_within_the_grace(
    session: TokenPair, database: InMemoryDatabase, how: str
):
    if how == "logout":
        await logout_at(database, NOW)(session.refresh_token)
    else:
        (stored,) = database.refresh_tokens.values()
        async with InMemoryUnitOfWork(database) as work:  # what a password change does
            await work.refresh_tokens.revoke_all_of(stored.account_id, NOW)
            await work.commit()

    with pytest.raises(InvalidRefreshToken):
        await refresh_at(database, NOW)(session.refresh_token)
