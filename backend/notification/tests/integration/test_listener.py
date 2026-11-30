import asyncio

import pytest

from notification.adapters.outbound.postgres.listener import RECONNECT_MAX_SECONDS, ring_on_new_entries
from notification.application.wake import Wake


async def test_while_the_database_is_down_it_waits_longer_and_longer_between_tries_up_to_a_limit():
    pauses: list[float] = []

    async def pause(seconds: float) -> None:
        pauses.append(seconds)
        if len(pauses) == 8:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await ring_on_new_entries("postgresql+psycopg://nobody:x@127.0.0.1:1/none", Wake(), pause=pause)

    assert pauses == [1, 2, 4, 8, 16, RECONNECT_MAX_SECONDS, RECONNECT_MAX_SECONDS, RECONNECT_MAX_SECONDS]
