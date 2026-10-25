from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    rabbitmq_url: str  # amqp://user:password@host:5672/

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")
