import os

import pytest

from auth.settings import Settings


@pytest.fixture(autouse=True)
def _no_telemetry(monkeypatch):
    # create_app sets up OpenTelemetry; the tests must not try to send spans anywhere
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")


@pytest.fixture(autouse=True)
def _clean_auth_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
