import os

import pytest

from user.settings import Settings


@pytest.fixture(autouse=True)
def _clean_user_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
