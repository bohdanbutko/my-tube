import math
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from auth.application.errors import TooManyAttempts

TOO_MANY_ATTEMPTS: dict[int | str, dict[str, Any]] = {
    429: {"description": "Too many attempts from this address or for this account; see Retry-After"}
}


def address_of(request: Request) -> str:
    """The address of the client (behind a proxy, uvicorn takes it from the headers of the proxies it trusts)."""
    return request.client.host if request.client else "unknown"


def register_too_many_attempts_handler(app: FastAPI) -> None:
    @app.exception_handler(TooManyAttempts)
    async def too_many_attempts(_request: Request, error: TooManyAttempts) -> JSONResponse:
        retry_after = max(1, math.ceil(error.retry_after.total_seconds()))
        content = {"detail": "Too many attempts, try again later"}
        return JSONResponse(status_code=429, content=content, headers={"Retry-After": str(retry_after)})
