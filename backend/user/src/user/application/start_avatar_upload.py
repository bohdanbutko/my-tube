from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from user.application.errors import InvalidAvatar
from user.application.ports import AvatarStorage

CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # bytes: a picture of a face, not a photograph of a wall
URL_LIFETIME = timedelta(minutes=10)


def pending_key(user_id: UUID) -> str:
    """The one place of a user for a picture that is on its way: a new upload takes the place of an old one, and the
    bucket drops what stays there after a day, so a picture that is never confirmed does not pile up."""
    return f"pending/{user_id}"


@dataclass(frozen=True)
class AvatarUpload:
    key: str  # given back to `ConfirmAvatar` when the file is sent
    url: str
    headers: dict[str, str]  # the browser sends exactly these with the PUT
    lifetime: timedelta


class StartAvatarUpload:
    """The user wants a new avatar: it checks the kind and the size of the file they are going to send, and gives a URL
    for the storage that works for that one file. Nothing is saved: the file goes to the place of the user for pictures
    on its way, and only `ConfirmAvatar` gives it a key that is kept."""

    def __init__(self, storage: AvatarStorage) -> None:
        self._storage = storage

    def __call__(self, user_id: UUID, content_type: str, size: int) -> AvatarUpload:
        if content_type not in CONTENT_TYPES:
            raise InvalidAvatar("content_type", f"an avatar is one of {', '.join(CONTENT_TYPES)}")
        if not 0 < size <= MAX_AVATAR_SIZE:
            raise InvalidAvatar("size", f"an avatar has 1 to {MAX_AVATAR_SIZE} bytes")
        key = pending_key(user_id)
        signed = self._storage.sign_upload(key, content_type, size, URL_LIFETIME)
        return AvatarUpload(key, signed.url, signed.headers, signed.lifetime)
