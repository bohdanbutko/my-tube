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
    first): every session of the account ends, and the owner signs in again. Except within `grace` after the refresh
    that replaced it: two tabs of one browser send the same cookie at the same moment, and the second gets a pair of
    its own (0034).
    """

    def __init__(
        self,
        unit_of_work: Callable[[], UnitOfWork],
        access_tokens: AccessTokens,
        now: Callable[[], datetime],
        refresh_lifetime: timedelta,
        grace: timedelta,
    ):
        self._unit_of_work = unit_of_work
        self._access_tokens = access_tokens
        self._now = now
        self._refresh_lifetime = refresh_lifetime
        self._grace = grace

    async def __call__(self, refresh_token: str) -> TokenPair:
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.refresh_tokens.find_by_hash(hash_secret(refresh_token))
            if token is None:
                raise InvalidRefreshToken
            retry = token.is_retry(now, self._grace)
            if token.revoked_at is not None and not retry:
                await unit_of_work.refresh_tokens.revoke_all_of(token.account_id, now)
                await unit_of_work.commit()
                raise InvalidRefreshToken
            if token.revoked_at is None and not token.is_usable(now):
                raise InvalidRefreshToken
            replacement, secret = RefreshToken.issue(token.account_id, now, self._refresh_lifetime)
            if not retry:
                await unit_of_work.refresh_tokens.update(token.replace_with(replacement.id, now))
            await unit_of_work.refresh_tokens.add(replacement)
            await unit_of_work.commit()
        return TokenPair(self._access_tokens.issue(token.account_id), secret)
