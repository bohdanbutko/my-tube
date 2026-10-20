from collections.abc import Callable
from datetime import datetime

from auth.application.errors import InvalidRefreshToken
from auth.application.ports import AccessToken, AccessTokens, UnitOfWork
from auth.domain.refresh_token import hash_secret


class RefreshAccessToken:
    def __init__(
        self, unit_of_work: Callable[[], UnitOfWork], access_tokens: AccessTokens, now: Callable[[], datetime]
    ):
        self._unit_of_work = unit_of_work
        self._access_tokens = access_tokens
        self._now = now

    async def __call__(self, refresh_token: str) -> AccessToken:
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.refresh_tokens.find_by_hash(hash_secret(refresh_token))
        if token is None or not token.is_usable(self._now()):
            raise InvalidRefreshToken
        return self._access_tokens.issue(token.account_id)
