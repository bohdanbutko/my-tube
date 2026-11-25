from dataclasses import dataclass
from uuid import UUID

from auth.domain.email import Email


@dataclass(frozen=True)
class UserRegistered:
    user_id: UUID
    email: Email


@dataclass(frozen=True)
class UserEmailChanged:
    user_id: UUID
    email: Email  # the new address


type DomainEvent = UserRegistered | UserEmailChanged
