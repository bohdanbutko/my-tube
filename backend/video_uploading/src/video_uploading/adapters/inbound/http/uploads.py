from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_uploading.application.errors import StorageUnavailable, UploadNotFound
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.sign_parts import SignParts
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.errors import InvalidParts, InvalidUpload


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
    status: Literal["started"]
    part_size: int
    parts_count: int
    uploaded: list[UploadedPartResponse]


Responses = dict[int | str, dict[str, Any]]


def _invalid(field: str, error: Exception) -> HTTPException:
    # the same shape as the validation errors of FastAPI itself, so a client handles one kind of 422
    detail = [{"loc": ["body", field], "msg": str(error), "type": f"invalid_{field}"}]
    return HTTPException(status_code=422, detail=detail)


def create_uploads_router(
    current_account: Callable[..., Awaitable[Principal]],
    start_upload: StartUpload,
    sign_parts: SignParts,
    get_upload: GetUpload,
) -> APIRouter:
    router = APIRouter(prefix="/uploads")
    Account = Annotated[Principal, Depends(current_account)]  # noqa: N806
    not_found: Responses = {404: {"description": "No such upload, or it is somebody else's"}}
    storage_down: Responses = {503: {"description": "The object storage is not available"}}

    @router.post("", status_code=201, responses=storage_down)
    async def start(request: StartUploadRequest, account: Account) -> UploadStarted:
        try:
            started = await start_upload(
                account.account_id, request.title, request.description, request.content_type, request.size
            )
        except InvalidUpload as error:
            raise _invalid(error.field, error) from error
        except StorageUnavailable as error:
            raise HTTPException(status_code=503, detail="The storage is not available") from error
        return UploadStarted(video_id=started.video_id, part_size=started.part_size, parts_count=started.parts_count)

    @router.post("/{video_id}/parts", responses=not_found)
    async def sign(video_id: UUID, request: SignPartsRequest, account: Account) -> PartsSigned:
        try:
            signed = await sign_parts(account.account_id, video_id, request.numbers)
        except InvalidParts as error:
            raise _invalid("numbers", error) from error
        except UploadNotFound as error:
            raise HTTPException(status_code=404, detail="No such upload") from error
        parts = [SignedPartResponse(number=part.number, url=part.url, length=part.length) for part in signed.parts]
        return PartsSigned(parts=parts, expires_at=signed.expires_at)

    @router.get("/{video_id}", responses=not_found | storage_down)
    async def progress(video_id: UUID, account: Account) -> UploadProgressResponse:
        try:
            progress = await get_upload(account.account_id, video_id)
        except UploadNotFound as error:
            raise HTTPException(status_code=404, detail="No such upload") from error
        except StorageUnavailable as error:
            raise HTTPException(status_code=503, detail="The storage is not available") from error
        return UploadProgressResponse(
            status=progress.status.value,
            part_size=progress.part_size,
            parts_count=progress.parts_count,
            uploaded=[UploadedPartResponse(number=part.number, size=part.size) for part in progress.uploaded],
        )

    return router
