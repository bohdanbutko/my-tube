from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mytube_common.http import invalid_field
from pydantic import BaseModel, SecretStr

from auth.adapters.inbound.http.limits import TOO_MANY_ATTEMPTS
from auth.application.attempt_limits import LimitedChangeEmail, LimitedChangePassword
from auth.application.errors import EmailAlreadyRegistered, InvalidAccessToken, InvalidCredentials
from auth.application.ports import AccessTokens
from auth.domain.errors import InvalidEmail, InvalidPassword

# auto_error is off so that a missing token is answered here, the same way as a bad one (401 with WWW-Authenticate).
_bearer = HTTPBearer(auto_error=False)

WRONG_PASSWORD = "The current password is wrong"
# 403 and not 401 for a wrong password: the user is signed in, and a client that renews its token on a 401 would
# renew it and repeat the request for nothing.
REFUSED: dict[int | str, dict[str, Any]] = {403: {"description": WRONG_PASSWORD}}


class ChangePasswordRequest(BaseModel):
    current_password: SecretStr  # never shown in an error response or a log
    new_password: SecretStr


class ChangeEmailRequest(BaseModel):
    password: SecretStr
    new_email: str


def account_of_the_token(access_tokens: AccessTokens) -> Callable[..., UUID]:
    """A FastAPI dependency: the account an access token of ours belongs to; 401 for a missing or bad one."""

    def current_account(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> UUID:
        try:
            if credentials is None:
                raise InvalidAccessToken
            return access_tokens.verify(credentials.credentials)
        except InvalidAccessToken as error:
            headers = {"WWW-Authenticate": "Bearer"}
            raise HTTPException(401, "Invalid or missing access token", headers=headers) from error

    return current_account


def create_account_router(
    change_password: LimitedChangePassword, change_email: LimitedChangeEmail, access_tokens: AccessTokens
) -> APIRouter:
    """What a signed-in user does with their own account: the access token says which one."""
    router = APIRouter()
    current_account = account_of_the_token(access_tokens)

    @router.post("/account/password", status_code=204, responses={**REFUSED, **TOO_MANY_ATTEMPTS})
    async def set_password(
        request: ChangePasswordRequest, account_id: Annotated[UUID, Depends(current_account)]
    ) -> Response:
        try:
            await change_password(
                account_id, request.current_password.get_secret_value(), request.new_password.get_secret_value()
            )
        except InvalidPassword as error:
            raise invalid_field("new_password", str(error)) from error
        except InvalidCredentials as error:
            raise HTTPException(403, WRONG_PASSWORD) from error
        return Response(status_code=204)

    @router.post(
        "/account/email",
        status_code=204,
        responses={**REFUSED, **TOO_MANY_ATTEMPTS, 409: {"description": "The email is taken"}},
    )
    async def set_email(request: ChangeEmailRequest, account_id: Annotated[UUID, Depends(current_account)]) -> Response:
        try:
            await change_email(account_id, request.password.get_secret_value(), request.new_email)
        except InvalidEmail as error:
            raise invalid_field("new_email", str(error)) from error
        except InvalidCredentials as error:
            raise HTTPException(403, WRONG_PASSWORD) from error
        except EmailAlreadyRegistered as error:
            raise HTTPException(409, "The email is already registered") from error
        return Response(status_code=204)

    return router
