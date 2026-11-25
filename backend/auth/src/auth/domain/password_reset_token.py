import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Self
from uuid import UUID, uuid7

from auth.domain.refresh_token import hash_secret

SECRET_BYTES = 32


@dataclass(frozen=True)
class PasswordResetToken:
    """The server side of a link to set a new password. The secret is in the link and in the email, never stored: only
    its hash is kept (0034). Short-lived and good for one use."""

    id: UUID
    account_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None = None

    @classmethod
    def issue(cls, account_id: UUID, now: datetime, lifetime: timedelta) -> tuple[Self, str]:
        secret = secrets.token_urlsafe(SECRET_BYTES)
        return cls(uuid7(), account_id, hash_secret(secret), now, now + lifetime), secret

    def is_usable(self, now: datetime) -> bool:
        """Not used, and the moment of expiry has not come (at that moment it is already too late)."""
        return self.used_at is None and now < self.expires_at
