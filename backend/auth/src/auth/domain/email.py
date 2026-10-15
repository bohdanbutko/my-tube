import re
from dataclasses import dataclass

from auth.domain.errors import InvalidEmail

MAX_LENGTH = 254  # the limit of an address in SMTP
# One @, something on both sides, a dot in the domain, no spaces. Whether the mailbox exists is for the confirmation
# email to find out, not for a stricter pattern.
PATTERN = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")


@dataclass(frozen=True)
class Email:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if len(normalized) > MAX_LENGTH or not PATTERN.fullmatch(normalized):
            raise InvalidEmail("not a valid email address")
        object.__setattr__(self, "value", normalized)  # frozen: set once, in the constructor

    def __str__(self) -> str:
        return self.value
