from dataclasses import dataclass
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
