from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, SecretStr

from auth.application.errors import EmailAlreadyRegistered
from auth.application.register_account import RegisterAccount
from auth.domain.errors import InvalidEmail, InvalidPassword


class SignUpRequest(BaseModel):
    email: str
    password: SecretStr  # never shown in an error response or a log


class AccountCreated(BaseModel):
    id: UUID


def invalid_input(field: str, error: Exception) -> HTTPException:
    # the same shape as the validation errors of FastAPI itself, so a client handles one kind of 422
    detail = [{"loc": ["body", field], "msg": str(error), "type": f"invalid_{field}"}]
    return HTTPException(status_code=422, detail=detail)


def create_accounts_router(register_account: RegisterAccount) -> APIRouter:
    router = APIRouter()

    @router.post("/accounts", status_code=201, responses={409: {"description": "The email is already registered"}})
    async def sign_up(request: SignUpRequest) -> AccountCreated:
        try:
            account_id = await register_account(request.email, request.password.get_secret_value())
        except InvalidEmail as error:
            raise invalid_input("email", error) from error
        except InvalidPassword as error:
            raise invalid_input("password", error) from error
        except EmailAlreadyRegistered as error:
            raise HTTPException(status_code=409, detail="The email is already registered") from error
        return AccountCreated(id=account_id)

    return router
