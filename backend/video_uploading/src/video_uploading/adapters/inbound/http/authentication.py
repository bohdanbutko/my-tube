from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header, HTTPException
from mytube_common.auth import InvalidToken, JwksUnavailable, JwtVerifier, Principal, bearer_token


def create_current_account(verifier: JwtVerifier) -> Callable[..., Awaitable[Principal]]:
    """A FastAPI dependency: who the access token of the request belongs to.

    A missing, expired, or forged token is a 401. When the keys of auth cannot be had at all the answer is a 503: the
    token may be fine, and telling the user to log in again would not help.
    """

    async def current_account(authorization: Annotated[str | None, Header()] = None) -> Principal:
        try:
            return await verifier.verify(bearer_token(authorization))
        except InvalidToken as error:
            raise HTTPException(
                401, "Invalid or missing access token", headers={"WWW-Authenticate": "Bearer"}
            ) from error
        except JwksUnavailable as error:
            raise HTTPException(503, "Access tokens cannot be verified right now") from error

    return current_account
