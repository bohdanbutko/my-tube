from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []

    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_")
