import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from video_processing.settings import Settings


def test_cors_origins_are_empty_by_default():
    assert Settings().cors_origins == []


def test_cors_origins_are_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_PROCESSING_CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == ["http://a.test"]


def test_env_without_prefix_is_ignored(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == []


def test_explicit_argument_wins_over_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_PROCESSING_CORS_ORIGINS", '["http://a.test"]')

    assert Settings(cors_origins=["http://b.test"]).cors_origins == ["http://b.test"]


def test_cors_origins_must_be_json(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_PROCESSING_CORS_ORIGINS", "http://a.test")

    with pytest.raises(SettingsError):
        Settings()


@pytest.mark.parametrize("name", ["DATABASE_URL", "RABBITMQ_URL"])
def test_the_addresses_of_the_database_and_the_broker_are_required(monkeypatch: pytest.MonkeyPatch, name: str):
    monkeypatch.delenv(f"VIDEO_PROCESSING_{name}")

    with pytest.raises(ValidationError, match=name.lower()):
        Settings()
