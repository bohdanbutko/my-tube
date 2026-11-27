from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    # Who asks for "my videos": the keys of the access tokens come from the JWKS of auth (0034).
    jwks_url: str
    jwt_issuer: str = "mytube-auth"
    jwt_audience: str = "mytube"

    model_config = SettingsConfigDict(env_prefix="VIDEO_CATALOG_")


class ConsumerSettings(BaseSettings):
    """The settings of the process that reads the events of the other services, which has no use for CORS."""

    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    consumer_group: str = "video-catalog"

    model_config = SettingsConfigDict(env_prefix="VIDEO_CATALOG_")


class ProjectionSettings(BaseSettings):
    """The settings of the rebuild of the projection, which needs only the database."""

    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    model_config = SettingsConfigDict(env_prefix="VIDEO_CATALOG_")
