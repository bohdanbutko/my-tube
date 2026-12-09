from datetime import timedelta
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from video_uploading.domain.upload import MIN_PART_SIZE

MiB = 1024 * 1024


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    # Who may upload: the keys of the access tokens come from the JWKS of auth (0034).
    jwks_url: str
    jwt_issuer: str = "mytube-auth"
    jwt_audience: str = "mytube"

    # The object storage (0036). The service calls `storage_endpoint`; the URLs it gives the browser are made for
    # `storage_public_endpoint`, which is the address the browser reaches (the same one when it is not set).
    storage_endpoint: str
    storage_public_endpoint: str | None = None
    storage_access_key: str
    storage_secret_key: SecretStr
    storage_bucket: str = "raw-videos"

    # What is accepted
    max_upload_size: int = Field(default=20 * 1024 * MiB, ge=1)  # bytes
    part_size: int = Field(default=16 * MiB, ge=MIN_PART_SIZE)  # bytes; larger when a file needs too many parts
    content_types: list[str] = ["video/mp4", "video/webm", "video/quicktime"]
    max_parts_per_request: int = Field(default=100, ge=1)
    part_url_lifetime: timedelta = timedelta(hours=1)

    # What one account may ask for (I-57): every upload costs storage, every request to process again costs work.
    max_open_uploads: int = Field(default=5, ge=1)  # started and not yet sent
    max_uploads_per_day: int = Field(default=50, ge=1)
    max_retry_requests: int = Field(default=5, ge=1)  # for one video, within the window
    retry_window: timedelta = timedelta(days=1)

    # The records of uploads that were never confirmed: the bucket aborts them after a day
    # (`infra/storage/buckets.yml`), so the record is kept a day longer, then a task of the service deletes it (I-05).
    abandoned_upload_age: timedelta = timedelta(days=2)
    cleanup_interval: timedelta = timedelta(hours=1)

    model_config = SettingsConfigDict(env_prefix="VIDEO_UPLOADING_")


class PublisherSettings(BaseSettings):
    """The settings of the outbox publisher process, which has no use for CORS and the like."""

    database_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    schemas_dir: Path = Path("schemas")  # <topic>/<Record>.avsc, relative to the working directory of the container

    model_config = SettingsConfigDict(env_prefix="VIDEO_UPLOADING_")
