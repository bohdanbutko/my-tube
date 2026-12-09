import unicodedata
from dataclasses import dataclass

from video_uploading.domain.errors import InvalidUpload

MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 5000


@dataclass(frozen=True)
class Title:
    value: str

    def __post_init__(self) -> None:
        trimmed = self.value.strip()
        if not trimmed or len(trimmed) > MAX_TITLE_LENGTH:
            raise InvalidUpload("title", f"a title has 1 to {MAX_TITLE_LENGTH} characters")
        # It goes into the subject of an email, which cannot have a line break; a title is one line anyway.
        if any(unicodedata.category(character) == "Cc" for character in trimmed):
            raise InvalidUpload("title", "a title is one line, with no control characters")
        object.__setattr__(self, "value", trimmed)  # frozen: set once, in the constructor


@dataclass(frozen=True)
class Description:
    value: str

    def __post_init__(self) -> None:
        trimmed = self.value.strip()
        if len(trimmed) > MAX_DESCRIPTION_LENGTH:
            raise InvalidUpload("description", f"a description has at most {MAX_DESCRIPTION_LENGTH} characters")
        object.__setattr__(self, "value", trimmed)
