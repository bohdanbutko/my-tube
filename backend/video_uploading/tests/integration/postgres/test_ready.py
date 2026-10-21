import pytest
from fastapi.testclient import TestClient

from video_uploading.bootstrap import create_app
from video_uploading.settings import Settings

pytestmark = pytest.mark.integration


def test_the_service_is_ready_when_its_database_answers(postgres_url: str):
    with TestClient(create_app(Settings(database_url=postgres_url))) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_service_is_not_ready_when_its_database_is_down():
    unreachable = Settings(database_url="postgresql+psycopg://uploading:uploading@127.0.0.1:1/uploading")
    with TestClient(create_app(unreachable)) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
