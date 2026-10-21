from pathlib import Path

from video_uploading.adapters.inbound.http.openapi import render_openapi
from video_uploading.bootstrap import create_app

SPEC = Path(__file__).parents[2] / "openapi.json"


def test_the_openapi_file_of_the_repository_describes_the_api_as_it_is():
    # The client is generated from this file, so it has to follow the code; `mise run openapi` rewrites it.
    assert SPEC.read_text() == render_openapi(create_app()), "openapi.json is out of date: run `mise run openapi`"


def test_the_document_names_the_endpoints_the_client_uses_and_says_they_need_a_bearer_token():
    document = create_app().openapi()

    assert {"/uploads", "/uploads/{video_id}/parts", "/uploads/{video_id}", "/uploads/{video_id}/complete"} <= set(
        document["paths"]
    )
    assert document["paths"]["/uploads"]["post"]["security"] == [{"HTTPBearer": []}]
