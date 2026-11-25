from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from mytube_common.auth import Principal
from pydantic import BaseModel

from user.adapters.inbound.http.profiles import ProfileResponse, profile_response
from user.application.confirm_avatar import ConfirmAvatar
from user.application.errors import AvatarNotUploaded, InvalidAvatar, StorageUnavailable
from user.application.start_avatar_upload import StartAvatarUpload


class AvatarUploadRequest(BaseModel):
    content_type: str  # the kind of the file the browser is going to send
    size: int  # its exact length in bytes


class AvatarUploadResponse(BaseModel):
    key: str  # given back to `/profile/avatar/confirm` when the file is sent
    url: str  # PUT the file here, with exactly `headers`
    headers: dict[str, str]
    expires_in: int  # seconds


class AvatarConfirmRequest(BaseModel):
    key: str


def create_avatar_router(
    current_account: Callable[..., Awaitable[Principal]],
    start: StartAvatarUpload,
    confirm: ConfirmAvatar,
    avatar_bucket: str,
) -> APIRouter:
    """The avatar goes to the storage straight from the browser, as a video does: a URL that works for one file, then a
    confirmation (0036)."""
    router = APIRouter()

    def refused(error: InvalidAvatar) -> HTTPException:
        detail = [{"loc": ["body", error.field], "msg": str(error), "type": f"invalid_{error.field}"}]
        return HTTPException(422, detail)

    @router.post("/profile/avatar", status_code=201)
    async def start_upload(
        request: AvatarUploadRequest, principal: Annotated[Principal, Depends(current_account)]
    ) -> AvatarUploadResponse:
        """The URL for the picture the user is going to send; nothing is saved until it is confirmed."""
        try:
            upload = start(principal.account_id, request.content_type, request.size)
        except InvalidAvatar as error:
            raise refused(error) from error
        return AvatarUploadResponse(
            key=upload.key, url=upload.url, headers=upload.headers, expires_in=int(upload.lifetime.total_seconds())
        )

    @router.post("/profile/avatar/confirm", responses={409: {"description": "No picture under this key yet"}})
    async def confirm_upload(
        request: AvatarConfirmRequest, principal: Annotated[Principal, Depends(current_account)]
    ) -> ProfileResponse:
        """The picture was sent: it is the avatar of the user now."""
        try:
            profile = await confirm(principal.account_id, request.key)
        except InvalidAvatar as error:
            raise refused(error) from error
        except AvatarNotUploaded as error:
            raise HTTPException(409, "No picture under this key") from error
        except StorageUnavailable as error:
            raise HTTPException(503, "The storage is not available now") from error
        return profile_response(profile, avatar_bucket)

    return router
