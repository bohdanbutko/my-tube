from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.complete_upload import CompleteUpload
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.retry_processing import RetryProcessing
from video_uploading.application.sign_parts import SignParts
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.upload import UploadStatus


class StartUploadRequest(BaseModel):
    title: str
    description: str = ""
    content_type: str
    size: int  # bytes


class UploadStarted(BaseModel):
    video_id: UUID
    part_size: int
    parts_count: int


class SignPartsRequest(BaseModel):
    numbers: list[int]


class SignedPartResponse(BaseModel):
    number: int
    url: str
    length: int


class PartsSigned(BaseModel):
    parts: list[SignedPartResponse]
    expires_at: datetime


class UploadedPartResponse(BaseModel):
    number: int
    size: int


class UploadProgressResponse(BaseModel):
    status: Literal["started", "confirmed"]
    part_size: int
    parts_count: int
    uploaded: list[UploadedPartResponse]


Responses = dict[int | str, dict[str, Any]]


class UploadConfirmed(BaseModel):
    video_id: UUID
    status: Literal["confirmed"]


def create_uploads_router(
    current_account: Callable[..., Awaitable[Principal]],
    start_upload: StartUpload,
    sign_parts: SignParts,
    get_upload: GetUpload,
    complete_upload: CompleteUpload,
    retry_processing: RetryProcessing,
    cancel_upload: CancelUpload,
) -> APIRouter:
    router = APIRouter(prefix="/uploads")
    Account = Annotated[Principal, Depends(current_account)]  # noqa: N806
    not_found: Responses = {404: {"description": "No such upload, or it is somebody else's"}}
    storage_down: Responses = {503: {"description": "The object storage is not available"}}
    too_many: Responses = {429: {"description": "The account has used what it may ask of the service"}}
    sent: Responses = {409: {"description": "The upload was sent already; it cannot be cancelled"}}
    incomplete: Responses = {409: {"description": "Some parts are not uploaded; send them and ask again"}}

    @router.post("", status_code=201, responses=storage_down | too_many)
    async def start(request: StartUploadRequest, account: Account) -> UploadStarted:
        started = await start_upload(
            account.account_id, request.title, request.description, request.content_type, request.size
        )
        return UploadStarted(video_id=started.video_id, part_size=started.part_size, parts_count=started.parts_count)

    @router.post("/{video_id}/parts", responses=not_found)
    async def sign(video_id: UUID, request: SignPartsRequest, account: Account) -> PartsSigned:
        signed = await sign_parts(account.account_id, video_id, request.numbers)
        parts = [SignedPartResponse(number=part.number, url=part.url, length=part.length) for part in signed.parts]
        return PartsSigned(parts=parts, expires_at=signed.expires_at)

    @router.get("/{video_id}", responses=not_found | storage_down)
    async def progress(video_id: UUID, account: Account) -> UploadProgressResponse:
        progress = await get_upload(account.account_id, video_id)
        return UploadProgressResponse(
            status="confirmed" if progress.status == UploadStatus.CONFIRMED else "started",  # a cancelled one is a 404
            part_size=progress.part_size,
            parts_count=progress.parts_count,
            uploaded=[UploadedPartResponse(number=part.number, size=part.size) for part in progress.uploaded],
        )

    @router.post("/{video_id}/complete", responses=not_found | storage_down | incomplete)
    async def complete(video_id: UUID, account: Account) -> UploadConfirmed:
        """Confirms the upload. Asking again after it was confirmed gives the same answer and tells nobody twice."""
        await complete_upload(account.account_id, video_id)
        return UploadConfirmed(video_id=video_id, status="confirmed")

    @router.post("/{video_id}/retry", status_code=202, responses=not_found | too_many)
    async def retry(video_id: UUID, account: Account) -> None:
        """Asks for the processing of a sent video again. Whether that is possible is decided where the video was
        processed: a video that did not fail, or cannot be helped, is left as it is."""
        await retry_processing(account.account_id, video_id)

    @router.delete("/{video_id}", status_code=204, responses=not_found | storage_down | sent)
    async def cancel(video_id: UUID, account: Account) -> None:
        """Gives up an upload that was not sent: its parts are dropped and it no longer counts against the quota."""
        await cancel_upload(account.account_id, video_id)

    return router
