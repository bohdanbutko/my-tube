from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    model_config = SettingsConfigDict(env_prefix="AUTH_")


class PublisherSettings(BaseSettings):
    """The settings of the outbox publisher process, which has no use for CORS and the like."""

    database_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    schemas_dir: Path = Path("schemas")  # <topic>/<Record>.avsc, relative to the working directory of the container

    model_config = SettingsConfigDict(env_prefix="AUTH_")
