import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from video_catalog.bootstrap import create_app
from video_catalog.settings import Settings


@pytest.fixture
def client() -> TestClient:
    settings = Settings(cors_origins=[])
    client = TestClient(create_app(settings))
    return client


def test_health_endpoint_returns_ok(client: TestClient):
    response: Response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_endpoint_returns_ok(client: TestClient):
    response: Response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
