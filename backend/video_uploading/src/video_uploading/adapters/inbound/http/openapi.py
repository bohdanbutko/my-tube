import json

from fastapi import FastAPI


def render_openapi(app: FastAPI) -> str:
    """The OpenAPI document of the service as the text of its file in the repository.

    The keys are sorted and the layout is fixed, so the file changes only when the API does.
    """
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
