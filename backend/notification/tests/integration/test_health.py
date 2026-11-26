import pytest
from fastapi.testclient import TestClient

from notification.bootstrap import create_app
from notification.settings import Settings

pytestmark = pytest.mark.integration

UNREACHABLE = "postgresql+psycopg://notification:notification@127.0.0.1:1/notification"


def client_of(database_url: str) -> TestClient:
    return TestClient(create_app(Settings(database_url=database_url, jwks_url="http://auth.test/jwks.json")))


def test_health_does_not_depend_on_the_database():
    response = client_of(UNREACHABLE).get("/health")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_ready_when_the_database_answers(postgres_url: str):
    response = client_of(postgres_url).get("/ready")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_not_ready_when_the_database_is_down():
    response = client_of(UNREACHABLE).get("/ready")

    assert (response.status_code, response.json()) == (503, {"status": "unavailable"})
