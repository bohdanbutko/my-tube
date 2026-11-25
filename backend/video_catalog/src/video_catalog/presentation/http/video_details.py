from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from mytube_common.auth import Principal
from pydantic import BaseModel

from video_catalog.application.commands.change_video_details import ChangeVideoDetails, ChangeVideoDetailsHandler
from video_catalog.domain.errors import InvalidDetails, NotTheAuthor, UnknownVideo


class VideoDetailsRequest(BaseModel):
    title: str
    description: str


def create_video_details_router(
    current_account: Callable[..., Awaitable[Principal]], change_details: ChangeVideoDetailsHandler
) -> APIRouter:
    router = APIRouter()

    @router.put(
        "/videos/{video_id}/details",
        status_code=204,
        responses={403: {"description": "Not the author"}, 404: {"description": "No such video"}},
    )
    async def put_details(
        video_id: UUID, request: VideoDetailsRequest, principal: Annotated[Principal, Depends(current_account)]
    ) -> Response:
        """The author sets the title and the description (the same text again changes nothing)."""
        try:
            await change_details(ChangeVideoDetails(video_id, principal.account_id, request.title, request.description))
        except UnknownVideo as error:
            raise HTTPException(404, "No such video") from error
        except NotTheAuthor as error:
            raise HTTPException(403, "Only the author can change the video") from error
        except InvalidDetails as error:
            detail = [{"loc": ["body", error.field], "msg": str(error), "type": f"invalid_{error.field}"}]
            raise HTTPException(422, detail) from error
        return Response(status_code=204)

    return router
