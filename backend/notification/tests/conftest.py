import os

import pytest

from notification.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _clean_notification_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the settings without a default; nothing connects before it is used
    monkeypatch.setenv(
        "NOTIFICATION_DATABASE_URL", "postgresql+psycopg://notification:notification@localhost/notification"
    )
    monkeypatch.setenv("NOTIFICATION_JWKS_URL", "http://auth.test/.well-known/jwks.json")
