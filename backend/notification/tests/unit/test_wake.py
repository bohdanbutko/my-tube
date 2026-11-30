import asyncio

from notification.application.wake import Wake


async def test_a_ring_wakes_everyone_who_waits():
    wake = Wake()
    waiting = [asyncio.create_task(wake.wait(wake.version, 5)) for _ in range(2)]
    await asyncio.sleep(0)

    wake.ring()

    await asyncio.wait_for(asyncio.gather(*waiting), timeout=1)


async def test_a_ring_that_came_after_the_look_is_not_missed():
    wake = Wake()
    seen = wake.version  # read before the look at the table
    wake.ring()  # an entry is added while the look is on its way

    await asyncio.wait_for(wake.wait(seen, 5), timeout=1)


async def test_it_gives_up_after_the_time_given():
    wake = Wake()

    await asyncio.wait_for(wake.wait(wake.version, 0.01), timeout=1)
