import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from notification.application.ports import InboxEntry, InboxReader


async def follow(
    inbox: InboxReader,
    user_id: UUID,
    after_id: int | None,
    poll_seconds: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[InboxEntry | None]:
    """What the user is told in the application, as it comes, for ever (the caller stops when the client leaves).

    It starts after `after_id`, the last entry the client saw; a client that has seen none starts from now, so a page
    that is opened is not flooded with what happened before. Every time it looked and found nothing it gives `None`:
    the beat that keeps the connection from being closed as idle.
    """
    last = await inbox.latest_id(user_id) if after_id is None else after_id
    while True:
        entries = await inbox.after(user_id, last, 50)
        if not entries:
            yield None
            await sleep(poll_seconds)
            continue
        for entry in entries:
            yield entry
            last = entry.id
