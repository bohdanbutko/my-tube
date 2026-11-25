import os

import pytest

from user.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _clean_user_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the settings without a default; nothing connects before it is used
    monkeypatch.setenv("USER_DATABASE_URL", "postgresql+psycopg://user:user@localhost/user")
    monkeypatch.setenv("USER_JWKS_URL", "http://auth.test/.well-known/jwks.json")
    monkeypatch.setenv("USER_STORAGE_ENDPOINT", "http://storage.test:9000")
    monkeypatch.setenv("USER_STORAGE_ACCESS_KEY", "access")
    monkeypatch.setenv("USER_STORAGE_SECRET_KEY", "secret")
