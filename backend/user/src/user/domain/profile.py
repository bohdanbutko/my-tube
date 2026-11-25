from dataclasses import dataclass, replace
from datetime import datetime
from typing import Self
from uuid import UUID

from user.domain.errors import InvalidProfile

MAX_NAME_LENGTH = 50
MAX_BIO_LENGTH = 500


@dataclass(frozen=True)
class Profile:
    """What others see of a user: the name, a few words about them, and the picture. The account (the email, the
    password) is in `auth`; the profile has nothing secret in it."""

    user_id: UUID
    display_name: str
    bio: str
    avatar_key: str | None  # the key of the picture in the bucket of avatars
    created_at: datetime

    @classmethod
    def first(cls, user_id: UUID, now: datetime) -> Self:
        """The profile of a user who has just signed up. The name is made from the id, not from the email: a profile is
        public, and the email is not."""
        return cls(user_id, f"user-{user_id.hex[-6:]}", "", None, now)

    def described(self, display_name: str, bio: str) -> Profile:
        """The same profile with a new name and bio (trimmed). Raises `InvalidProfile`."""
        display_name, bio = display_name.strip(), bio.strip()
        if not display_name or len(display_name) > MAX_NAME_LENGTH:
            raise InvalidProfile("display_name", f"a name has 1 to {MAX_NAME_LENGTH} characters")
        if len(bio) > MAX_BIO_LENGTH:
            raise InvalidProfile("bio", f"a bio has at most {MAX_BIO_LENGTH} characters")
        return replace(self, display_name=display_name, bio=bio)

    def with_avatar(self, key: str) -> Profile:
        return replace(self, avatar_key=key)
