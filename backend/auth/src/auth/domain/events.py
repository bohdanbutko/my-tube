from dataclasses import dataclass
from uuid import UUID

from auth.domain.email import Email


@dataclass(frozen=True)
class UserRegistered:
    user_id: UUID
    email: Email


type DomainEvent = UserRegistered
