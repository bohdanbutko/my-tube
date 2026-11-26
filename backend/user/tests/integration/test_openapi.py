from pathlib import Path

import pytest

from user.adapters.inbound.http.openapi import render_openapi
from user.bootstrap import create_app

pytestmark = pytest.mark.integration

SPEC = Path(__file__).parents[2] / "openapi.json"


def test_the_openapi_file_of_the_repository_describes_the_api_as_it_is():
    # The client is generated from this file, so it has to follow the code; `mise run openapi` rewrites it.
    assert SPEC.read_text() == render_openapi(create_app()), "openapi.json is out of date: run `mise run openapi`"
