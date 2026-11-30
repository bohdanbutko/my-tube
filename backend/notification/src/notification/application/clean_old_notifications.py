from collections.abc import Callable
from datetime import datetime, timedelta

from notification.application.ports import UnitOfWork


class CleanOldNotifications:
    """Deletes what the authors were told in the application long ago: nobody asks for it again (a client that was away
    longer than `retention` is not sent what it missed)."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], clock: Callable[[], datetime], retention: timedelta):
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._retention = retention

    async def __call__(self) -> int:
        async with self._unit_of_work() as unit_of_work:
            deleted = await unit_of_work.inbox.delete_before(self._clock() - self._retention)
            await unit_of_work.commit()
        return deleted
