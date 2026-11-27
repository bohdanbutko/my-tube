import asyncio

import pytest

from video_uploading.adapters.inbound.periodic import run_every


async def test_the_job_runs_again_and_again_even_after_it_failed_and_stops_when_cancelled():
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
