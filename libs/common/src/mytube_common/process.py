import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable

from mytube_common.observability import setup_logging, setup_metrics, setup_tracing

log = logging.getLogger(__name__)

RESTART_PAUSE = 5  # seconds before a process starts again after it stopped on an error


async def keep_running(
    run: Callable[[], Awaitable[None]], stop: asyncio.Event, what: str, pause: float = RESTART_PAUSE
) -> None:
    """Runs `run` until `stop` is set. When it stops on an error (a broker or a database that is down) it waits a little
    and starts again: the work that was not done is delivered again, so a pause is all a restart needs."""
    while not stop.is_set():
        try:
            await run()
        except Exception:
            log.exception("%s stopped on an error; it starts again in %s seconds", what, pause)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=pause)


async def run_every(seconds: float, job: Callable[[], Awaitable[object]]) -> None:
    """Runs the job again and again until the task is cancelled. A job that fails is logged and runs again."""
    while True:
        await asyncio.sleep(seconds)
        try:
            await job()
        except Exception:
            log.exception("a periodic job failed")


def run_process(run: Callable[[asyncio.Event], Awaitable[None]]) -> None:
    """The main of a container without an HTTP application (a consumer, a worker, the outbox publisher): the JSON logs
    and the spans (to the collector, when `OTEL_EXPORTER_OTLP_ENDPOINT` is set), then `run` until SIGTERM or SIGINT sets
    the event it is given, then the spans that are still waiting are sent."""
    setup_logging()
    provider = setup_tracing()
    meter_provider = setup_metrics()

    async def main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for signal_number in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(signal_number, stop.set)
        await run(stop)

    try:
        asyncio.run(main())
    finally:
        provider.shutdown()
        meter_provider.shutdown()
