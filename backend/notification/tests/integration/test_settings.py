import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from notification.settings import Settings


def test_cors_origins_are_empty_by_default():
    assert Settings().cors_origins == []


def test_cors_origins_are_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NOTIFICATION_CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == ["http://a.test"]


def test_env_without_prefix_is_ignored(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == []


def test_explicit_argument_wins_over_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NOTIFICATION_CORS_ORIGINS", '["http://a.test"]')

    assert Settings(cors_origins=["http://b.test"]).cors_origins == ["http://b.test"]


def test_cors_origins_must_be_json(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NOTIFICATION_CORS_ORIGINS", "http://a.test")

    with pytest.raises(SettingsError):
        Settings()


@pytest.mark.parametrize("name", ["STREAM_MAX_SECONDS", "MAX_STREAMS_PER_ACCOUNT"])
def test_a_limit_of_the_streams_that_is_not_positive_stops_the_start(monkeypatch: pytest.MonkeyPatch, name: str):
    monkeypatch.setenv(f"NOTIFICATION_{name}", "0")

    with pytest.raises(ValidationError, match=name.lower()):
        Settings()
