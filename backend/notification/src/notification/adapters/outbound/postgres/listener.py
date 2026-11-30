import asyncio
import logging
from collections.abc import Awaitable, Callable

import psycopg
from sqlalchemy.engine import make_url

from notification.adapters.outbound.postgres.tables import INBOX_CHANNEL
from notification.application.wake import Wake

log = logging.getLogger(__name__)

RECONNECT_SECONDS = 1.0
RECONNECT_MAX_SECONDS = 30.0  # a database that stays down is not asked every second, nor logged every second


async def ring_on_new_entries(
    database_url: str, wake: Wake, pause: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Rings `wake` each time an entry is added to the inbox, by any process, until the task is cancelled. It holds one
    connection for the whole process, however many streams are open. Notifications that came while it had no
    connection are lost, so the wake rings again once the connection is made: the streams look at the table."""
    dsn = make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)
    delay = RECONNECT_SECONDS
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as connection:
                await connection.execute(f"LISTEN {INBOX_CHANNEL}")
                delay = RECONNECT_SECONDS  # it worked: the next break is a new trouble
                wake.ring()
                async for _ in connection.notifies():
                    wake.ring()
        except psycopg.Error:
            log.exception("the connection that listens for new notifications broke")
        await pause(delay)
        delay = min(delay * 2, RECONNECT_MAX_SECONDS)
