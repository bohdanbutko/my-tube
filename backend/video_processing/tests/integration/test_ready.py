import pytest
from fastapi.testclient import TestClient

from video_processing.bootstrap import create_app
from video_processing.settings import Settings

pytestmark = pytest.mark.integration

DOWN_DATABASE = "postgresql+psycopg://processing:processing@127.0.0.1:1/processing"
DOWN_BROKER = "amqp://processing:processing@127.0.0.1:1/"


def ready(database_url: str, rabbitmq_url: str) -> tuple[int, dict]:
    with TestClient(create_app(Settings(database_url=database_url, rabbitmq_url=rabbitmq_url))) as client:
        response = client.get("/ready")
    return response.status_code, response.json()


def test_the_service_is_ready_when_its_database_and_its_broker_answer(postgres_url: str, rabbitmq_url: str):
    assert ready(postgres_url, rabbitmq_url) == (200, {"status": "ok"})


def test_the_service_is_not_ready_when_its_database_is_down(rabbitmq_url: str):
    assert ready(DOWN_DATABASE, rabbitmq_url) == (503, {"status": "unavailable"})


def test_the_service_is_not_ready_when_its_broker_is_down(postgres_url: str):
    assert ready(postgres_url, DOWN_BROKER) == (503, {"status": "unavailable"})


def test_the_service_is_not_ready_when_the_broker_refuses_its_credentials(postgres_url: str, rabbitmq_url: str):
    wrong_password = rabbitmq_url.replace("processing-password", "nope")

    assert ready(postgres_url, wrong_password) == (503, {"status": "unavailable"})
