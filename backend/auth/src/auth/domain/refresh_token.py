from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Self
from uuid import UUID, uuid7

from auth.domain.secret import hash_secret, new_secret


@dataclass(frozen=True)
class RefreshToken:
    """The server side of a refresh token. The secret itself is given to the client once and never stored."""

    id: UUID
    account_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    replaced_by: UUID | None = None  # set when a refresh took its place (and not when a logout revoked it)

    @classmethod
    def issue(cls, account_id: UUID, now: datetime, lifetime: timedelta) -> tuple[Self, str]:
        secret = new_secret()
        return cls(uuid7(), account_id, hash_secret(secret), now, now + lifetime), secret

    def is_usable(self, now: datetime) -> bool:
        """Not revoked, and the moment of expiry has not come (at that moment it is already too late)."""
        return self.revoked_at is None and now < self.expires_at

    def revoke(self, now: datetime) -> Self:
        """A token that is revoked already keeps the moment of its first revocation."""
        return self if self.revoked_at is not None else replace(self, revoked_at=now)

    def replace_with(self, replacement: UUID, now: datetime) -> Self:
        """The token a refresh uses up: revoked, and remembered as replaced."""
        return replace(self, revoked_at=now, replaced_by=replacement)

    def is_retry(self, now: datetime, grace: timedelta) -> bool:
        """Used again within `grace` after a refresh replaced it: the second tab of a browser that sent the same cookie
        at the same moment, not a thief. A token that a logout or a password change revoked is never a retry."""
        return (
            self.replaced_by is not None
            and self.revoked_at is not None
            and now < self.revoked_at + grace
            and now < self.expires_at
        )
