from collections.abc import Callable
from datetime import datetime

from auth.application.ports import UnitOfWork


class CleanExpiredTokens:
    """Deletes the refresh tokens and the links to set a new password whose time is over: they can do nothing any more,
    and the tables would only grow. A token that was revoked but has time left stays, as its reuse tells a theft."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._now = now

    async def __call__(self) -> int:
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            deleted = await unit_of_work.refresh_tokens.delete_expired(now)
            deleted += await unit_of_work.password_reset_tokens.delete_expired(now)
            await unit_of_work.commit()
        return deleted
