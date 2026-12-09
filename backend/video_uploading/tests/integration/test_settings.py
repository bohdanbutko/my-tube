import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from video_uploading.settings import Settings


def test_cors_origins_are_empty_by_default():
    assert Settings().cors_origins == []


def test_cors_origins_are_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_UPLOADING_CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == ["http://a.test"]


def test_env_without_prefix_is_ignored(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')

    assert Settings().cors_origins == []


def test_explicit_argument_wins_over_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_UPLOADING_CORS_ORIGINS", '["http://a.test"]')

    assert Settings(cors_origins=["http://b.test"]).cors_origins == ["http://b.test"]


def test_cors_origins_must_be_json(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIDEO_UPLOADING_CORS_ORIGINS", "http://a.test")

    with pytest.raises(SettingsError):
        Settings()


def test_the_database_url_is_required(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VIDEO_UPLOADING_DATABASE_URL")

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


@pytest.mark.parametrize(
    "name", ["RETRY_WINDOW", "OPEN_UPLOAD_AGE", "ABANDONED_UPLOAD_AGE", "CLEANUP_INTERVAL", "PART_URL_LIFETIME"]
)
def test_a_duration_that_is_not_positive_stops_the_start_and_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, name: str
):
    """A window of zero would silently switch off the limit it is the window of."""
    monkeypatch.setenv(f"VIDEO_UPLOADING_{name}", "0")

    with pytest.raises(ValidationError, match=name.lower()):
        Settings()
