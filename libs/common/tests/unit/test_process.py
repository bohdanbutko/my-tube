import asyncio

import pytest

from mytube_common.process import keep_running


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
