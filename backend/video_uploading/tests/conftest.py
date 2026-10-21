import os

import pytest

from video_uploading.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _no_telemetry(monkeypatch):
    # the application sets up OpenTelemetry in the later steps; the tests must not try to send spans anywhere
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")


@pytest.fixture(autouse=True)
def _clean_video_uploading_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the settings without a default; nothing connects before it is used
    monkeypatch.setenv("VIDEO_UPLOADING_DATABASE_URL", "postgresql+psycopg://uploading:uploading@localhost/uploading")
    monkeypatch.setenv("VIDEO_UPLOADING_JWKS_URL", "http://auth.test/.well-known/jwks.json")
    monkeypatch.setenv("VIDEO_UPLOADING_STORAGE_ENDPOINT", "http://storage.test:9000")
    monkeypatch.setenv("VIDEO_UPLOADING_STORAGE_ACCESS_KEY", "access")
    monkeypatch.setenv("VIDEO_UPLOADING_STORAGE_SECRET_KEY", "secret")
