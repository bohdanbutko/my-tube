class InvalidTransition(ValueError):
    """A video cannot make this move from the status it is in (a ready video cannot fail)."""


class ConcurrentChange(Exception):
    """The events of a video were changed by somebody else after this change read them: nothing was saved, and the
    change has to be decided again from what is stored now (optimistic concurrency, 0040)."""


class UnknownVideo(Exception):
    """The catalog does not know this video (its upload has not been read, so it has no author): to everybody, even to
    the one who made it, there is nothing to change yet."""


class NotTheAuthor(Exception):
    """Only the author of a video changes its title and description."""


class InvalidDetails(ValueError):
    """The title or the description cannot be what the user wrote; `field` says which."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
