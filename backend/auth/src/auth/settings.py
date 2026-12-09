from datetime import timedelta
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    cors_origins: list[str] = []
    database_url: str  # postgresql+psycopg://user:password@host:5432/database
    # The PEM file with the ES256 (P-256) private key that signs the access tokens: a secret mounted as a file (0034).
    jwt_private_key_file: Path
    jwt_issuer: str = "mytube-auth"
    # The tokens are meant for the services of this application (E14-S1); they all check it.
    jwt_audience: str = "mytube"
    # The services that may ask for a token (0045): a client id and the SHA-256 of its secret, as JSON.
    service_clients: dict[str, str] = {}
    access_token_lifetime: timedelta = timedelta(minutes=15)
    refresh_token_lifetime: timedelta = timedelta(days=30)
    # A refresh token used again within this time after a refresh is a second tab, not a theft (I-50).
    refresh_grace: timedelta = timedelta(seconds=10)
    # Browsers refuse a Secure cookie over plain HTTP on some platforms; switch it off for local development only.
    cookie_secure: bool = True
    # The page of the client that sets a new password; the link in the email is this address with `?token=<secret>`.
    password_reset_url: str = "http://localhost:5173/reset-password"
    password_reset_lifetime: timedelta = timedelta(minutes=30)

    # Limits on the attempts (E14-S3): the failures of a login for one email and for one address, the sign-ups and the
    # refreshes with a token that does not work for one address; they count within the window, and a key that reaches
    # the limit is locked for the lockout.
    login_max_failures_per_email: int = 5
    login_max_failures_per_address: int = 30
    signup_max_per_address: int = 20
    refresh_max_failures_per_address: int = 30
    # The wrong current passwords of a signed-in user (the change of the password or of the email), per account.
    password_check_max_failures: int = 5
    # The links to set a new password a client may ask for: from one address (429 after that), and for one email (the
    # rest are dropped without a word, so the answer does not tell which emails are known).
    password_reset_max_per_address: int = 10
    password_reset_max_per_email: int = 3
    attempt_window: timedelta = timedelta(minutes=15)
    attempt_lockout: timedelta = timedelta(minutes=15)
    # How often the counters that have nothing left to say are deleted (I-51).
    attempt_cleanup_interval: timedelta = timedelta(hours=1)
    # How often the refresh tokens and the links whose time is over are deleted.
    token_cleanup_interval: timedelta = timedelta(hours=1)

    model_config = SettingsConfigDict(env_prefix="AUTH_")


class PublisherSettings(BaseSettings):
    """The settings of the outbox publisher process, which has no use for CORS and the like."""

    database_url: str
    kafka_bootstrap_servers: str  # host:port
    schema_registry_url: str
    schemas_dir: Path = Path("schemas")  # <topic>/<Record>.avsc, relative to the working directory of the container

    model_config = SettingsConfigDict(env_prefix="AUTH_")
