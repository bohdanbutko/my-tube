from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from mytube_common.auth import Principal
from pydantic import BaseModel

from user.application.change_profile import ChangeProfile
from user.application.get_profile import GetProfile
from user.domain.errors import InvalidProfile
from user.domain.profile import Profile


class Avatar(BaseModel):
    bucket: str
    key: str


class ProfileResponse(BaseModel):
    user_id: UUID
    display_name: str
    bio: str
    avatar: Avatar | None


class ProfileRequest(BaseModel):
    display_name: str
    bio: str


def profile_response(profile: Profile, avatar_bucket: str) -> ProfileResponse:
    avatar = Avatar(bucket=avatar_bucket, key=profile.avatar_key) if profile.avatar_key else None
    return ProfileResponse(user_id=profile.user_id, display_name=profile.display_name, bio=profile.bio, avatar=avatar)


def create_profiles_router(
    current_account: Callable[..., Awaitable[Principal]],
    get_profile: GetProfile,
    change_profile: ChangeProfile,
    avatar_bucket: str,
) -> APIRouter:
    router = APIRouter()

    @router.get("/profiles/{user_id}", responses={404: {"description": "No such profile"}})
    async def profile(user_id: UUID) -> ProfileResponse:
        """The profile of a user: public, like their videos (`architecture/security.md`)."""
        found = await get_profile(user_id)
        if found is None:
            raise HTTPException(404, "No such profile")
        return profile_response(found, avatar_bucket)

    @router.put("/profile")
    async def put_profile(
        request: ProfileRequest, principal: Annotated[Principal, Depends(current_account)]
    ) -> ProfileResponse:
        """The user sets the name and the bio of their own profile: whose it is, the access token says."""
        try:
            changed = await change_profile(principal.account_id, request.display_name, request.bio)
        except InvalidProfile as error:
            detail = [{"loc": ["body", error.field], "msg": str(error), "type": f"invalid_{error.field}"}]
            raise HTTPException(422, detail) from error
        return profile_response(changed, avatar_bucket)

    return router
