from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    rabbitmq_url: str  # amqp://user:password@host:5672/

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")


class ConsumerSettings(BaseSettings):
    """The settings of the process that reads `video-uploads`, which has no use for CORS and the like."""

    database_url: str
    rabbitmq_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    consumer_group: str = "video-processing"
    # A job that is `queued` and that the queue has not taken for this long is put in the queue again (a lost message).
    requeue_after_minutes: float = 30
    requeue_every_seconds: float = 300

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")


class WorkerSettings(BaseSettings):
    """The settings of the process that transcodes: the queue, the database, the storage, and the limits."""

    database_url: str
    rabbitmq_url: str
    storage_endpoint: str
    storage_access_key: str
    storage_secret_key: SecretStr
    processed_bucket: str = "processed-videos"
    max_duration_minutes: float = 30  # a longer video fails with the reason too_long
    # A picture with more pixels (the default is 3840x2160) or more frames a second fails with the reason too_large: a
    # file from a stranger must not keep the worker busy for the whole attempt.
    max_pixels: int = 3840 * 2160
    max_frame_rate: float = 60
    # How long a stop lets the job in hand go on before it is given back. It must be shorter than the grace period of
    # the container (stop_grace_period in Compose), or the container is killed in the middle of the give-back.
    grace_seconds: float = 25
    max_attempts: int = 3  # a job that fails so many times fails for good
    job_timeout_minutes: float = 60  # an attempt that takes longer is a failed attempt
    retry_delay_seconds: float = 30  # before a failed attempt is tried again
    # How long a job whose state is not known waits before it goes back to the queue: a database that is down must not
    # make a worker try the same job again and again at once.
    requeue_pause_seconds: float = 5
    work_dir: Path | None = None  # where the files of a video are put while it is done (the temp folder if not set)

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")


class PublisherSettings(BaseSettings):
    """The settings of the outbox publisher process, which has no use for CORS and the like."""

    database_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    schemas_dir: Path = Path("schemas")  # <topic>/<Record>.avsc, relative to the working directory of the container

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")
