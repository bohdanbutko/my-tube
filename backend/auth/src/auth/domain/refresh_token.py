import hashlib
import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Self
from uuid import UUID, uuid7

SECRET_BYTES = 32


def hash_secret(secret: str) -> str:
    """The secret is random and long, so a fast hash is enough; the hash is what the database keeps."""
    return hashlib.sha256(secret.encode()).hexdigest()


@dataclass(frozen=True)
class RefreshToken:
    """The server side of a refresh token. The secret itself is given to the client once and never stored."""

    id: UUID
    account_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None

    @classmethod
    def issue(cls, account_id: UUID, now: datetime, lifetime: timedelta) -> tuple[Self, str]:
        secret = secrets.token_urlsafe(SECRET_BYTES)
        return cls(uuid7(), account_id, hash_secret(secret), now, now + lifetime), secret

    def is_usable(self, now: datetime) -> bool:
        """Not revoked, and the moment of expiry has not come (at that moment it is already too late)."""
        return self.revoked_at is None and now < self.expires_at

    def revoke(self, now: datetime) -> Self:
        """A token that is revoked already keeps the moment of its first revocation."""
        return self if self.revoked_at is not None else replace(self, revoked_at=now)
