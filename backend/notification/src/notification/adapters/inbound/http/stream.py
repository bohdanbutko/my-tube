import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from mytube_common.auth import Principal

from notification.application.follow import follow
from notification.application.ports import InboxEntry, InboxReader
from notification.application.wake import Wake

BEAT_SECONDS = 15  # a quiet stream sends a beat this often, well under the idle timeouts of proxies


def _frame(entry: InboxEntry | None) -> str:
    """One server-sent event; a beat (no entry) is a comment: the browser ignores it, a proxy sees traffic."""
    if entry is None:
        return ": beat\n\n"
    data = json.dumps(
        {"video_id": str(entry.video_id), "kind": entry.kind, "title": entry.title, "message": entry.message}
    )
    return f"id: {entry.id}\nevent: notification\ndata: {data}\n\n"


def create_stream_router(
    current_account: Callable[..., Awaitable[Principal]], inbox: InboxReader, wake: Wake, wait_seconds: float
) -> APIRouter:
    router = APIRouter()

    @router.get("/notifications/stream")
    async def stream(
        principal: Annotated[Principal, Depends(current_account)],
        last_event_id: Annotated[str | None, Header()] = None,
    ) -> StreamingResponse:
        """Server-sent events: what the signed-in user is told, as it comes. A client that reconnects gives the id of
        the last event it saw (`Last-Event-ID`) and gets what it missed; one that has seen none gets what comes next."""
        # The starting point is fixed before the first byte is sent, so what happens after the client sees the response
        # is always delivered, however soon (a client that has seen nothing starts from "now").
        after = (
            int(last_event_id)
            if last_event_id and last_event_id.isdigit()
            else await inbox.latest_id(principal.account_id)
        )

        async def frames() -> AsyncIterator[str]:
            yield _frame(None)  # the first bytes: the browser sees the connection is open at once
            last_sent = time.monotonic()
            async for entry in follow(inbox, principal.account_id, after, wake, wait_seconds):
                if entry is None and time.monotonic() - last_sent < BEAT_SECONDS:
                    continue
                last_sent = time.monotonic()
                yield _frame(entry)

        return StreamingResponse(
            frames(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
