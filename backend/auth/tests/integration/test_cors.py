import pytest
from fastapi.testclient import TestClient

from auth.bootstrap import create_app
from auth.settings import Settings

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


def test_credentials_are_allowed_for_the_allowed_origin_so_that_the_refresh_cookie_can_travel():
    client = _make_client(["http://allowed.test"])

    response = client.get("/health", headers={"Origin": "http://allowed.test"})

    assert response.headers["access-control-allow-credentials"] == "true"


def test_the_browser_may_post_json_with_credentials_from_the_allowed_origin():
    client = _make_client(["http://allowed.test"])

    # what a browser asks before it sends a POST with a JSON body and the cookie
    response = client.options(
        "/login",
        headers={
            "Origin": "http://allowed.test",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://allowed.test"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()
