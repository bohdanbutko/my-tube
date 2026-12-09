from datetime import timedelta
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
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
    # An open stream is checked for its token only when it is opened, so it ends after this long and the client comes
    # back with a token that is still good (the access token lives 15 minutes). One account may keep a few open.
    stream_max_seconds: float = Field(default=600.0, gt=0)
    max_streams_per_account: int = Field(default=5, ge=1)

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")


class ConsumerSettings(BaseSettings):
    """The settings of the process that reads the events of the other services, which has no use for CORS."""

    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    consumer_group: str = "notification"
    smtp_host: str
    smtp_port: int = 1025  # the port of Mailpit
    smtp_security: Literal["none", "starttls", "tls"] = "none"  # Mailpit has none; a real server needs one
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str = "my-tube <noreply@my-tube.local>"
    # How the service asks `auth` for the address of an author (0045): its client id and secret.
    auth_url: str
    auth_client_id: str = "notification"
    auth_client_secret: SecretStr

    # What the authors were told in the application is kept this long, and the old entries are deleted this often.
    retention: timedelta = timedelta(days=30)
    cleanup_interval: timedelta = timedelta(hours=1)

    @model_validator(mode="after")
    def _login_is_whole_and_encrypted(self) -> Self:
        if (self.smtp_username is None) != (self.smtp_password is None):
            raise ValueError("NOTIFICATION_SMTP_USERNAME and NOTIFICATION_SMTP_PASSWORD are set together")
        if self.smtp_username is not None and self.smtp_security == "none":
            raise ValueError("a login to the mail server needs NOTIFICATION_SMTP_SECURITY: it would go in the clear")
        return self

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")
