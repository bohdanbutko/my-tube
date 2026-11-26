from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def invalid_input(field: str, error: Exception) -> HTTPException:
    # the same shape as the validation errors of FastAPI itself, so a client handles one kind of 422
    detail = [{"loc": ["body", field], "msg": str(error), "type": f"invalid_{field}"}]
    return HTTPException(status_code=422, detail=detail)


async def _validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    # The default response also carries `input`, the value the client sent: for a request with a password
    # that would put the password into the response (and into whatever logs the response).
    detail = [{"loc": list(item["loc"]), "msg": item["msg"], "type": item["type"]} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)  # ty: ignore[invalid-argument-type]
