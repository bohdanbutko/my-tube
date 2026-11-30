from datetime import timedelta

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    # Who may follow the notifications: the keys of the access tokens come from the JWKS of auth (0034).
    jwks_url: str
    jwt_issuer: str = "mytube-auth"
    jwt_audience: str = "mytube"

    # The longest an open stream waits for the wake-up of a new entry before it looks anyway (a safety net and a beat).
    stream_wait_seconds: float = 10.0

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")


class ConsumerSettings(BaseSettings):
    """The settings of the process that reads the events of the other services, which has no use for CORS."""

    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    consumer_group: str = "notification"
    smtp_host: str
    smtp_port: int = 1025  # the port of Mailpit
    mail_from: str = "my-tube <noreply@my-tube.local>"
    # How the service asks `auth` for the address of an author (0045): its client id and secret.
    auth_url: str
    auth_client_id: str = "notification"
    auth_client_secret: SecretStr

    # What the authors were told in the application is kept this long, and the old entries are deleted this often.
    retention: timedelta = timedelta(days=30)
    cleanup_interval: timedelta = timedelta(hours=1)

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")
