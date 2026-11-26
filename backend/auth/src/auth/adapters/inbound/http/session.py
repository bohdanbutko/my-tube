import contextlib
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Request, Response
from fastapi.responses import JSONResponse

from auth.adapters.inbound.http.cookies import REFRESH_COOKIE, clear_refresh_cookie, set_refresh_cookie
from auth.adapters.inbound.http.limits import TOO_MANY_ATTEMPTS, address_of
from auth.adapters.inbound.http.responses import AccessTokenResponse
from auth.application.attempt_limits import LimitedRefresh
from auth.application.errors import InvalidRefreshToken
from auth.application.logout import Logout


def create_session_router(
    refresh_access_token: LimitedRefresh, logout: Logout, cookie_secure: bool, refresh_lifetime: timedelta
) -> APIRouter:
    """Renewing the access token and logging out, both by the refresh cookie (0034)."""
    router = APIRouter()

    description = "The refresh token is missing, unknown, expired, or revoked"
    unauthorized: dict[int | str, dict[str, Any]] = {401: {"description": description}, **TOO_MANY_ATTEMPTS}

    @router.post("/refresh", response_model=AccessTokenResponse, responses=unauthorized)
    async def refresh(
        request: Request,
        response: Response,
        refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
    ) -> AccessTokenResponse | JSONResponse:
        renewed = None
        if refresh_token is not None:
            with contextlib.suppress(InvalidRefreshToken):
                renewed = await refresh_access_token(refresh_token, address_of(request))
        if renewed is None:
            refused = JSONResponse(status_code=401, content={"detail": "Invalid refresh token"})
            clear_refresh_cookie(refused, cookie_secure)  # a cookie that cannot work is not sent again
            return refused
        set_refresh_cookie(response, renewed.refresh_token, refresh_lifetime, cookie_secure)
        return AccessTokenResponse(access_token=renewed.access_token.value, expires_in=renewed.access_token.expires_in)

    @router.post("/logout", status_code=204)
    async def log_out(refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None) -> Response:
        if refresh_token is not None:
            await logout(refresh_token)
        response = Response(status_code=204)
        clear_refresh_cookie(response, cookie_secure)
        return response

    return router
