from dataclasses import replace
from datetime import timedelta
from uuid import uuid7

from in_memory import NOW, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.clean_expired_tokens import CleanExpiredTokens
from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import RefreshToken

ACCOUNT = uuid7()


def refresh(expires_in: timedelta, revoked: bool = False) -> RefreshToken:
    token, _ = RefreshToken.issue(ACCOUNT, NOW - timedelta(days=60), timedelta(days=60) + expires_in)
    return token.revoke(NOW - timedelta(days=1)) if revoked else token


def reset(expires_in: timedelta, used: bool = False) -> PasswordResetToken:
    token, _ = PasswordResetToken.issue(ACCOUNT, NOW - timedelta(hours=5), timedelta(hours=5) + expires_in)
    return replace(token, used_at=NOW) if used else token


async def test_the_tokens_that_are_past_their_time_are_deleted_and_the_others_stay():
    database = InMemoryDatabase()
    old_refresh, kept_refresh, revoked_but_alive = (
        refresh(-timedelta(days=1)),
        refresh(timedelta(days=1)),
        refresh(timedelta(days=1), revoked=True),  # kept: a token that is used again after its revocation is a theft
    )
    old_reset, kept_reset, used_but_alive = (
        reset(-timedelta(minutes=1)),
        reset(timedelta(minutes=1)),
        reset(timedelta(minutes=1), used=True),
    )
    database.refresh_tokens.update({t.id: t for t in (old_refresh, kept_refresh, revoked_but_alive)})
    database.password_reset_tokens.update({t.id: t for t in (old_reset, kept_reset, used_but_alive)})

    deleted = await CleanExpiredTokens(lambda: InMemoryUnitOfWork(database), lambda: NOW)()

    assert deleted == 2
    assert set(database.refresh_tokens) == {kept_refresh.id, revoked_but_alive.id}
    assert set(database.password_reset_tokens) == {kept_reset.id, used_but_alive.id}
