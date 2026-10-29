import pytest
from fastapi.testclient import TestClient

from video_catalog.bootstrap import create_app
from video_catalog.settings import Settings

pytestmark = pytest.mark.integration


def test_health_endpoint_returns_ok():
    client = TestClient(create_app(Settings(cors_origins=[])))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_endpoint_returns_ok_when_the_database_answers(database_url: str):
    client = TestClient(create_app(Settings(database_url=database_url)))

    assert client.get("/ready").json() == {"status": "ok"}


def test_ready_endpoint_answers_503_while_the_database_is_down():
    unreachable = "postgresql+psycopg://catalog:catalog@127.0.0.1:1/catalog"
    client = TestClient(create_app(Settings(database_url=unreachable)))

    response = client.get("/ready")

    assert (response.status_code, response.json()) == (503, {"status": "unavailable"})
