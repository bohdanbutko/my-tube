from collections.abc import Awaitable, Callable
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_catalog.application.queries.get_video_page import GetVideoPage, GetVideoPageHandler, VideoNotFound
from video_catalog.presentation.http.feed import Preview


class RenditionResponse(BaseModel):
    name: str
    width: int
    height: int
    bitrate: int
    playlist_key: str


class Playback(BaseModel):
    bucket: str
    master_playlist_key: str
    renditions: list[RenditionResponse]


class VideoPageResponse(BaseModel):
    video_id: UUID
    title: str
    description: str
    author_id: UUID
    ready_at: datetime
    duration_seconds: float
    preview: Preview
    playback: Playback


def create_video_page_router(
    current_account: Callable[..., Awaitable[Principal]], get_video_page: GetVideoPageHandler
) -> APIRouter:
    router = APIRouter()

    @router.get("/videos/{video_id}", dependencies=[Depends(current_account)])
    async def video_page(video_id: UUID) -> VideoPageResponse:
        try:
            page = await get_video_page(GetVideoPage(video_id))
        except VideoNotFound as error:
            raise HTTPException(status_code=404, detail="no such video") from error
        return VideoPageResponse(
            video_id=page.video_id,
            title=page.title,
            description=page.description,
            author_id=page.author_id,
            ready_at=page.ready_at,
            duration_seconds=page.duration_seconds,
            preview=Preview(bucket=page.bucket, key=page.preview_key),
            playback=Playback(
                bucket=page.bucket,
                master_playlist_key=page.master_playlist_key,
                renditions=[RenditionResponse(**vars(rendition)) for rendition in page.renditions],
            ),
        )

    return router
