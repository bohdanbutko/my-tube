from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mytube_common.http import register_validation_error_handler

from video_uploading.application.errors import (
    QuotaExceeded,
    StorageUnavailable,
    UploadAlreadySent,
    UploadIncomplete,
    UploadNotFound,
)
from video_uploading.domain.errors import InvalidParts, InvalidUpload


def register_error_handlers(app: FastAPI) -> None:
    """What the use cases raise becomes the answer of the API, so the endpoints only say what they do."""
    register_validation_error_handler(app)
    app.add_exception_handler(InvalidUpload, _invalid_upload)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(InvalidParts, _invalid_parts)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(UploadNotFound, _not_found)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(UploadIncomplete, _incomplete)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(UploadAlreadySent, _already_sent)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(QuotaExceeded, _quota_exceeded)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(StorageUnavailable, _storage_unavailable)  # ty: ignore[invalid-argument-type]


def _unprocessable(field: str, error: Exception) -> JSONResponse:
    # the same shape as the validation errors of FastAPI itself, so a client handles one kind of 422
    detail = [{"loc": ["body", field], "msg": str(error), "type": f"invalid_{field}"}]
    return JSONResponse(status_code=422, content={"detail": detail})


async def _invalid_upload(_request: Request, error: InvalidUpload) -> JSONResponse:
    return _unprocessable(error.field, error)


async def _invalid_parts(_request: Request, error: InvalidParts) -> JSONResponse:
    return _unprocessable("numbers", error)


async def _not_found(_request: Request, _error: UploadNotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "No such upload"})


async def _incomplete(_request: Request, error: UploadIncomplete) -> JSONResponse:
    detail = {"message": "Some parts are not uploaded", "missing_parts": error.missing}
    return JSONResponse(status_code=409, content={"detail": detail})


async def _already_sent(_request: Request, _error: UploadAlreadySent) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "The upload was sent already"})


async def _storage_unavailable(_request: Request, _error: StorageUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "The storage is not available"})


async def _quota_exceeded(_request: Request, _error: QuotaExceeded) -> JSONResponse:
    return JSONResponse(status_code=429, content={"detail": "Too many uploads or requests for this account"})
