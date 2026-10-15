import os

import pytest

from auth.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _no_telemetry(monkeypatch):
    # create_app sets up OpenTelemetry; the tests must not try to send spans anywhere
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")


@pytest.fixture(autouse=True)
def _clean_auth_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the one setting without a default; the engine connects only when it is used
    monkeypatch.setenv("AUTH_DATABASE_URL", "postgresql+psycopg://auth:auth@localhost/auth")
