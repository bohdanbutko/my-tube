class InvalidAvatar(ValueError):
    """The picture cannot be an avatar (a kind we do not take, too big, not the user's); `field` says which part."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class AvatarNotUploaded(Exception):
    """There is no picture in the storage under this key (it was not sent, or is not as it should be)."""


class StorageUnavailable(Exception):
    """The object storage cannot be reached."""
