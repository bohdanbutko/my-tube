import asyncio


class Wake:
    """Tells the streams of one process that something may have been added to the inbox, so they look at once and not
    at the next turn of their wait. A stream reads `version` before it looks and waits with it: a ring that came during
    the look is not lost."""

    def __init__(self) -> None:
        self._version = 0
        self._rung = asyncio.Event()

    @property
    def version(self) -> int:
        return self._version

    def ring(self) -> None:
        self._version += 1
        rung, self._rung = self._rung, asyncio.Event()
        rung.set()

    async def wait(self, seen: int, seconds: float) -> None:
        """Returns when the wake rang after `seen` was read, or after `seconds`."""
        if self._version != seen:
            return
        try:
            await asyncio.wait_for(self._rung.wait(), seconds)
        except TimeoutError:
            pass
