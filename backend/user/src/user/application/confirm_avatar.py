from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from user.application.errors import AvatarNotUploaded, InvalidAvatar
from user.application.ports import AvatarStorage, UnitOfWork
from user.application.start_avatar_upload import MAX_AVATAR_SIZE
from user.domain.profile import Profile


class ConfirmAvatar:
    """The file is in the storage: the picture under this key becomes the avatar of the user. Only a key under the id
    of the user is taken (nobody points their avatar at another user's file), and only an object that is there and has
    a sane size. The storage already refused a body of another length than its URL was made for; this is a second
    line."""

    def __init__(
        self, unit_of_work: Callable[[], UnitOfWork], storage: AvatarStorage, now: Callable[[], datetime]
    ) -> None:
        self._unit_of_work = unit_of_work
        self._storage = storage
        self._now = now

    async def __call__(self, user_id: UUID, key: str) -> Profile:
        if not key.startswith(f"{user_id}/"):
            raise InvalidAvatar("key", "this picture is not yours")
        size = await self._storage.object_size(key)
        if size is None or not 0 < size <= MAX_AVATAR_SIZE:
            raise AvatarNotUploaded
        async with self._unit_of_work() as work:
            profile = await work.profiles.find(user_id) or Profile.first(user_id, self._now())
            changed = profile.with_avatar(key)
            await work.profiles.save(changed)
            await work.commit()
        return changed
