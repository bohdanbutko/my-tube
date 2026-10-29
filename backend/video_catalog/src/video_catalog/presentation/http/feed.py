import base64
import binascii
import json
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from video_catalog.application.queries.get_feed import FeedCursor, GetFeed, GetFeedHandler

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
    duration_seconds: float
    ready_at: datetime


class FeedResponse(BaseModel):
    items: list[FeedItemResponse]
    next_cursor: str | None  # opaque: give it back as `cursor` to get the next page


def encode_cursor(cursor: FeedCursor) -> str:
    raw = json.dumps({"ready_at": cursor.ready_at.isoformat(), "video_id": str(cursor.video_id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(value: str) -> FeedCursor:
    try:
        raw = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
        return FeedCursor(datetime.fromisoformat(raw["ready_at"]), UUID(raw["video_id"]))
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=422, detail="the cursor is not one this service gave") from error


def create_feed_router(get_feed: GetFeedHandler) -> APIRouter:
    router = APIRouter()

    @router.get("/videos")
    async def feed(
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    ) -> FeedResponse:
        page = await get_feed(GetFeed(decode_cursor(cursor) if cursor else None, limit))
        return FeedResponse(
            items=[
                FeedItemResponse(
                    video_id=item.video_id,
                    title=item.title,
                    author_id=item.author_id,
                    preview=Preview(bucket=item.bucket, key=item.preview_key),
                    duration_seconds=item.duration_seconds,
                    ready_at=item.ready_at,
                )
                for item in page.items
            ],
            next_cursor=encode_cursor(page.next_cursor) if page.next_cursor else None,
        )

    return router
