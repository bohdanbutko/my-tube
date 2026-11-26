from fastapi import HTTPException


def invalid_field(field: str, message: str) -> HTTPException:
    # the same shape as the validation errors of FastAPI itself, so a client handles one kind of 422
    detail = [{"loc": ["body", field], "msg": message, "type": f"invalid_{field}"}]
    return HTTPException(422, detail)
