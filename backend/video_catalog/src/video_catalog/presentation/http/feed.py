from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_catalog.application.queries.get_feed import FeedCursor, GetFeed, GetFeedHandler
from video_catalog.presentation.http.cursor import decode_cursor, encode_cursor

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class Preview(BaseModel):
    bucket: str
    key: str


class FeedItemResponse(BaseModel):
    video_id: UUID
    title: str
    author_id: UUID
    preview: Preview
    master_playlist_key: str  # in the bucket of `preview`
    duration_seconds: float
    ready_at: datetime


class FeedResponse(BaseModel):
    items: list[FeedItemResponse]
    next_cursor: str | None  # opaque: give it back as `cursor` to get the next page


def create_feed_router(current_account: Callable[..., Awaitable[Principal]], get_feed: GetFeedHandler) -> APIRouter:
    router = APIRouter()

    @router.get("/videos", dependencies=[Depends(current_account)])
    async def feed(
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    ) -> FeedResponse:
        page = await get_feed(GetFeed(FeedCursor(*decode_cursor(cursor)) if cursor else None, limit))
        return FeedResponse(
            items=[
                FeedItemResponse(
                    video_id=item.video_id,
                    title=item.title,
                    author_id=item.author_id,
                    preview=Preview(bucket=item.bucket, key=item.preview_key),
                    master_playlist_key=item.master_playlist_key,
                    duration_seconds=item.duration_seconds,
                    ready_at=item.ready_at,
                )
                for item in page.items
            ],
            next_cursor=encode_cursor(page.next_cursor.ready_at, page.next_cursor.video_id)
            if page.next_cursor
            else None,
        )

    return router
