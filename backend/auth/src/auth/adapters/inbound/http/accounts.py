from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from mytube_common.http import invalid_field
from pydantic import BaseModel, SecretStr

from auth.adapters.inbound.http.limits import TOO_MANY_ATTEMPTS, address_of
from auth.application.attempt_limits import LimitedRegisterAccount
from auth.application.errors import EmailAlreadyRegistered
from auth.domain.errors import InvalidEmail, InvalidPassword


class SignUpRequest(BaseModel):
    email: str
    password: SecretStr  # never shown in an error response or a log


class AccountCreated(BaseModel):
    id: UUID


def create_accounts_router(register_account: LimitedRegisterAccount) -> APIRouter:
    router = APIRouter()

    responses: dict[int | str, dict[str, Any]] = {409: {"description": "The email is already registered"}}

    @router.post("/accounts", status_code=201, responses={**responses, **TOO_MANY_ATTEMPTS})
    async def sign_up(request: SignUpRequest, http_request: Request) -> AccountCreated:
        try:
            password = request.password.get_secret_value()
            account_id = await register_account(request.email, password, address_of(http_request))
        except InvalidEmail as error:
            raise invalid_field("email", str(error)) from error
        except InvalidPassword as error:
            raise invalid_field("password", str(error)) from error
        except EmailAlreadyRegistered as error:
            raise HTTPException(status_code=409, detail="The email is already registered") from error
        return AccountCreated(id=account_id)

    return router
