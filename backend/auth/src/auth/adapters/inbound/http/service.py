from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr

from auth.application.errors import AccountNotFound, InvalidAccessToken, InvalidServiceCredentials
from auth.application.service_tokens import IssueServiceToken, LookUpEmail

_bearer = HTTPBearer(auto_error=False)


class ServiceTokenRequest(BaseModel):
    client_id: str
    client_secret: SecretStr  # never shown in an error response or a log


class ServiceTokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


class EmailResponse(BaseModel):
    email: str


def create_service_router(issue_service_token: IssueServiceToken, look_up_email: LookUpEmail) -> APIRouter:
    """What the other services ask of `auth` (0045); the browser client does not use it, so OpenAPI leaves it out."""
    router = APIRouter(include_in_schema=False)

    @router.post("/service-token")
    def get_service_token(request: ServiceTokenRequest) -> ServiceTokenResponse:
        try:
            token = issue_service_token(request.client_id, request.client_secret.get_secret_value())
        except InvalidServiceCredentials as error:
            raise HTTPException(401, "Invalid client id or secret", headers={"WWW-Authenticate": "Bearer"}) from error
        return ServiceTokenResponse(access_token=token.value, expires_in=token.expires_in)

    @router.get("/accounts/{account_id}/email")
    async def get_email(
        account_id: UUID, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
    ) -> EmailResponse:
        try:
            if credentials is None:
                raise InvalidAccessToken
            return EmailResponse(email=await look_up_email(credentials.credentials, account_id))
        except InvalidAccessToken as error:
            headers = {"WWW-Authenticate": "Bearer"}
            raise HTTPException(401, "Invalid or missing service token", headers=headers) from error
        except AccountNotFound as error:
            raise HTTPException(404, "No such account") from error

    return router
