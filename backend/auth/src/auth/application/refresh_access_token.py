from collections.abc import Callable
from datetime import datetime, timedelta

from auth.application.errors import InvalidRefreshToken
from auth.application.login import TokenPair
from auth.application.ports import AccessTokens, UnitOfWork
from auth.domain.refresh_token import RefreshToken
from auth.domain.secret import hash_secret


class RefreshAccessToken:
    """Exchanges a refresh token for a new pair: the old token is revoked, so each one works once.

    A token that was revoked already and comes back is taken for a stolen copy (the thief or the owner used it
    first): every session of the account ends, and the owner signs in again.
    """

    def __init__(
        self,
        unit_of_work: Callable[[], UnitOfWork],
        access_tokens: AccessTokens,
        now: Callable[[], datetime],
        refresh_lifetime: timedelta,
    ):
        self._unit_of_work = unit_of_work
        self._access_tokens = access_tokens
        self._now = now
        self._refresh_lifetime = refresh_lifetime

    async def __call__(self, refresh_token: str) -> TokenPair:
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.refresh_tokens.find_by_hash(hash_secret(refresh_token))
            if token is None:
                raise InvalidRefreshToken
            if token.revoked_at is not None:
                await unit_of_work.refresh_tokens.revoke_all_of(token.account_id, now)
                await unit_of_work.commit()
                raise InvalidRefreshToken
            if not token.is_usable(now):
                raise InvalidRefreshToken
            await unit_of_work.refresh_tokens.update(token.revoke(now))
            replacement, secret = RefreshToken.issue(token.account_id, now, self._refresh_lifetime)
            await unit_of_work.refresh_tokens.add(replacement)
            await unit_of_work.commit()
        return TokenPair(self._access_tokens.issue(token.account_id), secret)
