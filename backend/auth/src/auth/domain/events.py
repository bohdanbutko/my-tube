from dataclasses import dataclass
from uuid import UUID

from auth.domain.email import Email


@dataclass(frozen=True)
class UserRegistered:
    user_id: UUID


@dataclass(frozen=True)
class UserEmailChanged:
    """The address of the account changed. It does not say to what: whoever needs it asks `auth` (0045)."""

    user_id: UUID


@dataclass(frozen=True)
class PasswordResetRequested:
    """A user asked for a new password. The link carries the secret of the token: it goes to the email and nowhere else,
    so its topic is kept for an hour only (`architecture/security.md`)."""

    user_id: UUID
    email: Email
    reset_link: str


type DomainEvent = UserRegistered | UserEmailChanged | PasswordResetRequested
