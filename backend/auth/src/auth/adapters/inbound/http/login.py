from datetime import timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, SecretStr

from auth.adapters.inbound.http.cookies import set_refresh_cookie
from auth.application.errors import InvalidCredentials
from auth.application.login import Login


class LoginRequest(BaseModel):
    email: str
    password: SecretStr  # never shown in an error response or a log


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int  # seconds


def create_login_router(login: Login, cookie_secure: bool, refresh_lifetime: timedelta) -> APIRouter:
    router = APIRouter()

    @router.post("/login", responses={401: {"description": "Invalid email or password"}})
    async def log_in(request: LoginRequest, response: Response) -> AccessTokenResponse:
        try:
            result = await login(request.email, request.password.get_secret_value())
        except InvalidCredentials as error:
            # one answer for a wrong password, an unknown email, and an email that cannot exist
            raise HTTPException(status_code=401, detail="Invalid email or password") from error
        set_refresh_cookie(response, result.refresh_token, refresh_lifetime, cookie_secure)
        return AccessTokenResponse(access_token=result.access_token.value, expires_in=result.access_token.expires_in)

    return router
