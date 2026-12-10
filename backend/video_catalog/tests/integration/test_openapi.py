from pathlib import Path

import pytest

from video_catalog.bootstrap import create_app
from video_catalog.presentation.http.openapi import render_openapi
from video_catalog.settings import Settings

pytestmark = pytest.mark.integration

SPEC = Path(__file__).parents[2] / "openapi.json"


def test_the_openapi_file_of_the_repository_describes_the_api_as_it_is():
    # The client is generated from this file, so it has to follow the code; `mise run openapi` rewrites it.
    document = render_openapi(
        create_app(
            Settings(
                database_url="postgresql+psycopg://openapi:openapi@localhost/openapi",
                jwks_url="http://auth.test/jwks.json",
            )
        )
    )

    assert SPEC.read_text() == document, "openapi.json is out of date: run `mise run openapi`"


def test_every_endpoint_of_the_videos_needs_a_token():
    paths = create_app().openapi()["paths"]

    for path in ("/videos", "/videos/{video_id}", "/me/videos"):
        assert paths[path]["get"]["security"] == [{"HTTPBearer": []}]
