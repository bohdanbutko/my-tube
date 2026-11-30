from collections.abc import AsyncIterator
from uuid import UUID

from notification.application.ports import InboxEntry, InboxReader
from notification.application.wake import Wake


async def follow(
    inbox: InboxReader,
    user_id: UUID,
    after_id: int | None,
    wake: Wake,
    wait_seconds: float,
) -> AsyncIterator[InboxEntry | None]:
    """What the user is told in the application, as it comes, for ever (the caller stops when the client leaves).

    It starts after `after_id`, the last entry the client saw; a client that has seen none starts from now, so a page
    that is opened is not flooded with what happened before. When it found nothing it gives `None` (the beat that keeps
    the connection from being closed as idle) and waits for the wake to ring, at most `wait_seconds`, before it looks
    again: the ring is the way an entry reaches it, the time is a safety net.
    """
    last = await inbox.latest_id(user_id) if after_id is None else after_id
    while True:
        seen = wake.version
        entries = await inbox.after(user_id, last, 50)
        if not entries:
            yield None
            await wake.wait(seen, wait_seconds)
            continue
        for entry in entries:
            yield entry
            last = entry.id
