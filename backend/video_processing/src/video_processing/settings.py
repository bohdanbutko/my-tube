from pydantic_settings import BaseSettings, SettingsConfigDict

PROCESSED_BUCKET = "processed-videos"  # the default of every process of the service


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
    processed_bucket: str = PROCESSED_BUCKET

    model_config = SettingsConfigDict(env_prefix="VIDEO_PROCESSING_")
