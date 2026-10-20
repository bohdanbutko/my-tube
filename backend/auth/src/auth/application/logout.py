from collections.abc import Callable
from datetime import datetime

from auth.application.ports import UnitOfWork
from auth.domain.refresh_token import hash_secret


class Logout:
    """Revokes the refresh token. A token that is unknown or revoked already is no error: the client is logged out."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._now = now

    async def __call__(self, refresh_token: str) -> None:
        async with self._unit_of_work() as unit_of_work:
            token = await unit_of_work.refresh_tokens.find_by_hash(hash_secret(refresh_token))
            if token is None or token.revoked_at is not None:
                return
            await unit_of_work.refresh_tokens.update(token.revoke(self._now()))
            await unit_of_work.commit()
