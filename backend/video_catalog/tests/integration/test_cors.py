from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from video_catalog.bootstrap import create_app
from video_catalog.settings import Settings

ALLOW_ORIGIN = "access-control-allow-origin"


def _make_client(origins: list[str]) -> TestClient:
    settings = Settings(cors_origins=origins)
    app = create_app(settings)
    client = TestClient(app)
    return client


def test_allowed_origin_gets_cors_header():
    client = _make_client(["http://allowed.test"])

    response = client.get("/health", headers={"Origin": "http://allowed.test"})

    assert response.status_code == 200
    assert response.headers[ALLOW_ORIGIN] == "http://allowed.test"


def test_other_origin_gets_no_cors_header():
    client = _make_client(["http://allowed.test"])

    response = client.get("/health", headers={"Origin": "http://evil.test"})

    assert response.status_code == 200
    assert ALLOW_ORIGIN not in response.headers


def test_no_origins_allowed_by_default():
    client = _make_client([])

    response = client.get("/health", headers={"Origin": "http://allowed.test"})

    assert response.status_code == 200
    assert ALLOW_ORIGIN not in response.headers


def test_request_without_origin_works_and_has_no_cors_header():
    client = _make_client(["http://allowed.test"])

    response = client.get("/health")

    assert response.status_code == 200
    assert ALLOW_ORIGIN not in response.headers


@pytest.mark.parametrize("origin", ["http://a.test", "http://b.test"])
def test_each_allowed_origin_gets_its_own_value(origin: str):
    client = _make_client(["http://a.test", "http://b.test"])

    response = client.get("/health", headers={"Origin": origin})

    assert response.headers[ALLOW_ORIGIN] == origin


def test_preflight_from_allowed_origin_succeeds():
    client = _make_client(["http://allowed.test"])

    response = client.options(
        "/health",
        headers={"Origin": "http://allowed.test", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers[ALLOW_ORIGIN] == "http://allowed.test"


def test_preflight_from_other_origin_is_rejected():
    client = _make_client(["http://allowed.test"])

    response = client.options(
        "/health",
        headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 400
    assert ALLOW_ORIGIN not in response.headers


def test_preflight_of_a_request_with_the_access_token_is_allowed():
    client = _make_client(["http://allowed.test"])

    response = client.options(
        "/me/videos",
        headers={
            "Origin": "http://allowed.test",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


def test_the_preflight_of_a_put_with_the_token_and_a_json_body_is_allowed():
    client = _make_client(["http://allowed.test"])

    response = client.options(
        f"/videos/{UUID(int=1)}/details",
        headers={
            "Origin": "http://allowed.test",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]
