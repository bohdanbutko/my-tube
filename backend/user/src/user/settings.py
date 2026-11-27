from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database

    # Who edits a profile: the keys of the access tokens come from the JWKS of auth (0034).
    jwks_url: str
    jwt_issuer: str = "mytube-auth"
    jwt_audience: str = "mytube"

    # The object storage of the avatars (0036): the service calls `storage_endpoint`; the URLs it gives the browser
    # are made for `storage_public_endpoint`, the address the browser reaches (the same one when it is not set).
    storage_endpoint: str
    storage_public_endpoint: str | None = None
    storage_access_key: str
    storage_secret_key: SecretStr
    storage_bucket: str = "avatars"

    model_config = SettingsConfigDict(env_prefix="USER_")


class ConsumerSettings(BaseSettings):
    """The settings of the process that reads the events of the other services, which has no use for CORS."""

    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    consumer_group: str = "user"

    model_config = SettingsConfigDict(env_prefix="USER_")
