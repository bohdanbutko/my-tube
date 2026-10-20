import contextlib
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Response
from fastapi.responses import JSONResponse

from auth.adapters.inbound.http.cookies import REFRESH_COOKIE, clear_refresh_cookie
from auth.adapters.inbound.http.responses import AccessTokenResponse
from auth.application.errors import InvalidRefreshToken
from auth.application.logout import Logout
from auth.application.refresh_access_token import RefreshAccessToken


def create_session_router(refresh_access_token: RefreshAccessToken, logout: Logout, cookie_secure: bool) -> APIRouter:
    """Renewing the access token and logging out, both by the refresh cookie (0034)."""
    router = APIRouter()

    description = "The refresh token is missing, unknown, expired, or revoked"
    unauthorized: dict[int | str, dict[str, Any]] = {401: {"description": description}}

    @router.post("/refresh", response_model=AccessTokenResponse, responses=unauthorized)
    async def refresh(
        refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
    ) -> AccessTokenResponse | JSONResponse:
        access_token = None
        if refresh_token is not None:
            with contextlib.suppress(InvalidRefreshToken):
                access_token = await refresh_access_token(refresh_token)
        if access_token is None:
            refused = JSONResponse(status_code=401, content={"detail": "Invalid refresh token"})
            clear_refresh_cookie(refused, cookie_secure)  # a cookie that cannot work is not sent again
            return refused
        return AccessTokenResponse(access_token=access_token.value, expires_in=access_token.expires_in)

    @router.post("/logout", status_code=204)
    async def log_out(refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None) -> Response:
        if refresh_token is not None:
            await logout(refresh_token)
        response = Response(status_code=204)
        clear_refresh_cookie(response, cookie_secure)
        return response

    return router
