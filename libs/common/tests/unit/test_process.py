import asyncio

import pytest

from mytube_common.process import keep_running, run_every


async def test_a_run_that_stops_on_an_error_is_started_again_after_a_pause_and_not_after_the_stop():
    stop = asyncio.Event()
    runs = 0

    async def run() -> None:
        nonlocal runs
        runs += 1
        if runs < 3:
            raise ConnectionError("the broker is down")
        stop.set()  # the third run ends the process

    await asyncio.wait_for(keep_running(run, stop, "the test", pause=0.01), timeout=5)

    assert runs == 3


async def test_the_pause_after_an_error_ends_at_once_when_the_process_is_stopped():
    stop = asyncio.Event()

    async def run() -> None:
        stop.set()
        raise ConnectionError("down")

    # a pause of a minute must not hold the stop back
    await asyncio.wait_for(keep_running(run, stop, "the test", pause=60), timeout=5)


@pytest.mark.parametrize("pause", [0.01])
async def test_a_run_that_returns_ends_the_loop_when_stop_is_set(pause: float):
    stop = asyncio.Event()
    calls = 0

    async def run() -> None:
        nonlocal calls
        calls += 1
        stop.set()

    await keep_running(run, stop, "the test", pause=pause)

    assert calls == 1


async def test_run_every_runs_the_job_again_and_again_even_after_it_failed_and_stops_when_cancelled():
    runs = 0

    async def job() -> None:
        nonlocal runs
        runs += 1
        if runs == 1:
            raise RuntimeError("the database is down for a moment")

    task = asyncio.create_task(run_every(0.01, job))
    async with asyncio.timeout(5):
        while runs < 3:  # noqa: PLR2004
            await asyncio.sleep(0.01)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
