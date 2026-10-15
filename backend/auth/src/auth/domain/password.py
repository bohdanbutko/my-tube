from dataclasses import dataclass, field

from auth.domain.errors import InvalidPassword

MIN_LENGTH = 8
MAX_LENGTH = 128  # the limit also keeps the hashing of a huge input from being used to overload the service


@dataclass(frozen=True)
class Password:
    """A plain password as typed by the user. It is never stored, logged, or shown."""

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if not MIN_LENGTH <= len(self.value) <= MAX_LENGTH:
            raise InvalidPassword(f"a password has {MIN_LENGTH} to {MAX_LENGTH} characters")

    def __str__(self) -> str:
        return "Password(***)"
