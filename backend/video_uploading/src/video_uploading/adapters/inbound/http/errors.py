from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def _validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    # The default response also carries `input`, the value the client sent; the 422 of this service has the same shape
    # for what the framework finds and for what the domain finds, and never repeats the input.
    detail = [{"loc": list(item["loc"]), "msg": item["msg"], "type": item["type"]} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)  # ty: ignore[invalid-argument-type]
