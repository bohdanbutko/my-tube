import os

import pytest

from video_processing.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _no_telemetry(monkeypatch):
    # create_app sets up OpenTelemetry; the tests must not try to send spans anywhere
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")


@pytest.fixture(autouse=True)
def _clean_video_processing_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the settings without a default; nothing connects before it is used
    monkeypatch.setenv(
        "VIDEO_PROCESSING_DATABASE_URL", "postgresql+psycopg://processing:processing@localhost/processing"
    )
    monkeypatch.setenv("VIDEO_PROCESSING_RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
