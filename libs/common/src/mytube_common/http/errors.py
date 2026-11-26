from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def invalid_field(field: str, message: str) -> HTTPException:
    """A 422 for a field of the body that the domain refused, in the shape of the validation errors of FastAPI itself,
    so a client handles one kind of 422."""
    detail = [{"loc": ["body", field], "msg": message, "type": f"invalid_{field}"}]
    return HTTPException(422, detail)


async def _validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    # The default response also carries `input`, the value the client sent: for a request with a password that would
    # put the password into the response (and into whatever logs the response).
    detail = [{"loc": list(item["loc"]), "msg": item["msg"], "type": item["type"]} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def register_validation_error_handler(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)  # ty: ignore[invalid-argument-type]
