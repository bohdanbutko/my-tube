from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []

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

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")
