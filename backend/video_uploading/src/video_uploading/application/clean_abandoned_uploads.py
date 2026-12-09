from collections.abc import Callable
from datetime import datetime, timedelta

from video_uploading.application.ports import UnitOfWork


class CleanAbandonedUploads:
    """Deletes the records of uploads that were never confirmed or were cancelled: the storage drops the parts of the
    first by its own rule, and the cancelled ones are kept only for the count of the day."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], clock: Callable[[], datetime], max_age: timedelta):
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._max_age = max_age

    async def __call__(self) -> int:
        async with self._unit_of_work() as unit_of_work:
            deleted = await unit_of_work.uploads.delete_unfinished_before(self._clock() - self._max_age)
            await unit_of_work.commit()
        return deleted
