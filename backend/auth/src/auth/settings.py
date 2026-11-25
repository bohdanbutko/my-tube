from datetime import timedelta
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    # The PEM file with the ES256 (P-256) private key that signs the access tokens: a secret mounted as a file (0034).
    jwt_private_key_file: Path
    jwt_issuer: str = "mytube-auth"
    access_token_lifetime: timedelta = timedelta(minutes=15)
    refresh_token_lifetime: timedelta = timedelta(days=30)
    # Browsers refuse a Secure cookie over plain HTTP on some platforms; switch it off for local development only.
    cookie_secure: bool = True
    # The page of the client that sets a new password; the link in the email is this address with `?token=<secret>`.
    password_reset_url: str = "http://localhost:5173/reset-password"
    password_reset_lifetime: timedelta = timedelta(minutes=30)

    model_config = SettingsConfigDict(env_prefix="AUTH_")


class PublisherSettings(BaseSettings):
    """The settings of the outbox publisher process, which has no use for CORS and the like."""

    database_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    schemas_dir: Path = Path("schemas")  # <topic>/<Record>.avsc, relative to the working directory of the container

    model_config = SettingsConfigDict(env_prefix="AUTH_")
