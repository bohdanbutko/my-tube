from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_catalog.application.queries.get_my_videos import GetMyVideos, GetMyVideosHandler, MyVideosCursor
from video_catalog.domain.video import VideoStatus
from video_catalog.presentation.http.cursor import decode_cursor, encode_cursor
from video_catalog.presentation.http.feed import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, Preview


class MyVideoResponse(BaseModel):
    video_id: UUID
    title: str
    status: VideoStatus
    uploaded_at: datetime
    preview: Preview | None  # only a video that is ready has one
    duration_seconds: float | None
    failure_reason: str | None  # only a video that failed has one
    retryable: bool | None  # only a video that failed has it: whether processing it again could help


class MyVideosResponse(BaseModel):
    items: list[MyVideoResponse]
    next_cursor: str | None  # opaque: give it back as `cursor` to get the next page


def create_my_videos_router(
    current_account: Callable[..., Awaitable[Principal]], get_my_videos: GetMyVideosHandler
) -> APIRouter:
    router = APIRouter()

    @router.get("/me/videos")
    async def my_videos(
        principal: Annotated[Principal, Depends(current_account)],
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    ) -> MyVideosResponse:
        page = await get_my_videos(
            GetMyVideos(principal.account_id, MyVideosCursor(*decode_cursor(cursor)) if cursor else None, limit)
        )
        return MyVideosResponse(
            items=[
                MyVideoResponse(
                    video_id=item.video_id,
                    title=item.title,
                    status=item.status,
                    uploaded_at=item.uploaded_at,
                    preview=Preview(bucket=item.bucket, key=item.preview_key)
                    if item.bucket and item.preview_key
                    else None,
                    duration_seconds=item.duration_seconds,
                    failure_reason=item.failure_reason,
                    retryable=item.retryable,
                )
                for item in page.items
            ],
            next_cursor=encode_cursor(page.next_cursor.uploaded_at, page.next_cursor.video_id)
            if page.next_cursor
            else None,
        )

    return router
