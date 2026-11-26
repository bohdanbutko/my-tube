import hashlib
import secrets

SECRET_BYTES = 32


def new_secret() -> str:
    """A random secret for a token: given to the client or put in a link, never stored."""
    return secrets.token_urlsafe(SECRET_BYTES)


def hash_secret(secret: str) -> str:
    """The secret is random and long, so a fast hash is enough; the hash is what the database keeps."""
    return hashlib.sha256(secret.encode()).hexdigest()
