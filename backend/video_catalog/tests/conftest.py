import os

import pytest

from video_catalog.settings import Settings

pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]


@pytest.fixture(autouse=True)
def _clean_video_catalog_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
    # the setting without a default; nothing connects before it is used
    monkeypatch.setenv("VIDEO_CATALOG_DATABASE_URL", "postgresql+psycopg://catalog:catalog@localhost/catalog")
    monkeypatch.setenv("VIDEO_CATALOG_JWKS_URL", "http://auth.test/.well-known/jwks.json")
