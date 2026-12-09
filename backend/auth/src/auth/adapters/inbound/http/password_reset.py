from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from mytube_common.http import invalid_field
from pydantic import BaseModel, SecretStr

from auth.adapters.inbound.http.limits import TOO_MANY_ATTEMPTS, address_of
from auth.application.attempt_limits import LimitedPasswordReset
from auth.application.errors import InvalidResetToken
from auth.application.reset_password import ResetPassword
from auth.domain.errors import InvalidPassword


class PasswordResetRequest(BaseModel):
    email: str


class NewPasswordRequest(BaseModel):
    token: SecretStr  # the secret of the link; never shown in an error response or a log
    new_password: SecretStr


def create_password_reset_router(
    request_password_reset: LimitedPasswordReset, reset_password: ResetPassword
) -> APIRouter:
    router = APIRouter()

    @router.post("/password-reset", status_code=202, responses=TOO_MANY_ATTEMPTS)
    async def ask_for_a_link(
        request: PasswordResetRequest, http_request: Request, background: BackgroundTasks
    ) -> Response:
        """The same answer for an email that is known and for one that is not: an email goes out only in the first case,
        and nobody learns from the answer which emails are registered. The work is done after the answer, so it does
        not take longer for an email that is known (the time would tell)."""
        await request_password_reset.admit(address_of(http_request))
        background.add_task(request_password_reset, request.email)
        return Response(status_code=202)

    @router.post(
        "/password-reset/confirm",
        status_code=204,
        responses={400: {"description": "The link is unknown, used, or old"}},
    )
    async def set_new_password(request: NewPasswordRequest) -> Response:
        try:
            await reset_password(request.token.get_secret_value(), request.new_password.get_secret_value())
        except InvalidPassword as error:
            raise invalid_field("new_password", str(error)) from error
        except InvalidResetToken as error:
            raise HTTPException(400, "The link is unknown, used, or old") from error
        return Response(status_code=204)

    return router
