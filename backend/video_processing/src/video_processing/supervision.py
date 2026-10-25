import asyncio
import logging
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)

RETRY_PAUSE = 5  # seconds before a process starts again after it stopped on an error


async def keep_running(
    run: Callable[[], Awaitable[None]], stop: asyncio.Event, what: str, pause: float = RETRY_PAUSE
) -> None:
    """Runs `run` until `stop` is set. When it stops on an error (a broker or a database that is down) it waits a little
    and starts again: the work that was not done is delivered again, so a pause is all a restart needs."""
    while not stop.is_set():
        try:
            await run()
        except Exception:
            log.exception("%s stopped on an error; it starts again in %s seconds", what, pause)
            try:
                await asyncio.wait_for(stop.wait(), timeout=pause)
            except TimeoutError:
                pass
