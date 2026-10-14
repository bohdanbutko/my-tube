import os

import pytest

from video_processing.settings import Settings


@pytest.fixture(autouse=True)
def _clean_video_processing_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith(Settings.model_config["env_prefix"]):
            monkeypatch.delenv(name)
