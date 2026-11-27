import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from auth.settings import Settings


def test_cors_origins_are_empty_by_default():
    assert Settings().cors_origins == []


def test_cors_origins_are_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == ["http://a.test"]


def test_env_without_prefix_is_ignored(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == []


def test_explicit_argument_wins_over_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_CORS_ORIGINS", '["http://a.test"]')

    assert Settings(cors_origins=["http://b.test"]).cors_origins == ["http://b.test"]


def test_cors_origins_must_be_json(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_CORS_ORIGINS", "http://a.test")

    with pytest.raises(SettingsError):
        Settings()


def test_the_database_url_is_required(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AUTH_DATABASE_URL")

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


def test_the_service_clients_are_read_as_json_from_the_environment(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_SERVICE_CLIENTS", '{"notification": "abc123"}')

    assert Settings().service_clients == {"notification": "abc123"}
    monkeypatch.delenv("AUTH_SERVICE_CLIENTS")
    assert Settings().service_clients == {}
