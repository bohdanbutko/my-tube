from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from mytube_common.auth import InvalidToken, JwksUnavailable, JwtVerifier, Principal

# auto_error is off so that a missing token is answered here, the same way as a bad one (401 with WWW-Authenticate).
# The scheme is also what puts "needs a bearer token" into the OpenAPI document of the service.
_bearer = HTTPBearer(auto_error=False)


def create_current_account(verifier: JwtVerifier) -> Callable[..., Awaitable[Principal]]:
    """A FastAPI dependency: who the access token of the request belongs to.

    A missing, expired, or forged token is a 401. When the keys of auth cannot be had at all the answer is a 503: the
    token may be fine, and telling the user to log in again would not help.
    """

    async def current_account(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> Principal:
        try:
            if credentials is None:
                raise InvalidToken("the request has no bearer token")
            return await verifier.verify(credentials.credentials)
        except InvalidToken as error:
            raise HTTPException(
                401, "Invalid or missing access token", headers={"WWW-Authenticate": "Bearer"}
            ) from error
        except JwksUnavailable as error:
            raise HTTPException(503, "Access tokens cannot be verified right now") from error

    return current_account
