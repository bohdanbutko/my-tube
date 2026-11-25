from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from auth.domain.email import Email


@dataclass(frozen=True)
class Account:
    """A user's credentials. The profile lives in the `user` service."""

    id: UUID
    email: Email
    password_hash: str
    created_at: datetime

    def with_password_hash(self, password_hash: str) -> Account:
        return replace(self, password_hash=password_hash)

    def with_email(self, email: Email) -> Account:
        return replace(self, email=email)
