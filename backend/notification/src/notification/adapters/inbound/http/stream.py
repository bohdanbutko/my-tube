import json
import time
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse, StreamingResponse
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
    current_account: Callable[..., Awaitable[Principal]],
    inbox: InboxReader,
    wake: Wake,
    wait_seconds: float,
    max_seconds: float,
    max_per_account: int,
) -> APIRouter:
    router = APIRouter()
    open_streams: Counter[UUID] = Counter()  # by account, in this process

    @router.get("/notifications/stream", responses={429: {"description": "The account has too many streams open"}})
    async def stream(
        principal: Annotated[Principal, Depends(current_account)],
        last_event_id: Annotated[str | None, Header()] = None,
    ) -> Response:
        """Server-sent events: what the signed-in user is told, as it comes. A client that reconnects gives the id of
        the last event it saw (`Last-Event-ID`) and gets what it missed; one that has seen none gets what comes next.

        The token is looked at when the stream is opened, so a stream ends by itself after `max_seconds` and the client
        comes back with a token that is still good; an account may keep `max_per_account` open (a tab each)."""
        if open_streams[principal.account_id] >= max_per_account:
            return JSONResponse(
                {"detail": "Too many streams are open for this account"}, status_code=429, headers={"Retry-After": "5"}
            )
        # The starting point is fixed before the first byte is sent, so what happens after the client sees the response
        # is always delivered, however soon (a client that has seen nothing starts from "now").
        after = (
            int(last_event_id)
            if last_event_id and last_event_id.isdigit()
            else await inbox.latest_id(principal.account_id)
        )

        async def frames() -> AsyncIterator[str]:
            open_streams[principal.account_id] += 1
            try:
                yield _frame(None)  # the first bytes: the browser sees the connection is open at once
                started = last_sent = time.monotonic()
                async for entry in follow(inbox, principal.account_id, after, wake, wait_seconds):
                    if time.monotonic() - started >= max_seconds:
                        return
                    if entry is None and time.monotonic() - last_sent < BEAT_SECONDS:
                        continue
                    last_sent = time.monotonic()
                    yield _frame(entry)
            finally:
                open_streams[principal.account_id] -= 1

        return StreamingResponse(
            frames(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
