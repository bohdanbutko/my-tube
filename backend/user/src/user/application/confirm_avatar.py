import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid7

from user.application.errors import AvatarNotUploaded, InvalidAvatar, StorageUnavailable
from user.application.ports import AvatarStorage, UnitOfWork
from user.application.start_avatar_upload import MAX_AVATAR_SIZE, pending_key
from user.domain.profile import Profile

log = logging.getLogger(__name__)


class ConfirmAvatar:
    """The file is in the storage: the picture on its way becomes the avatar of the user. Only the place of this user
    for such a picture is taken (nobody points their avatar at another user's file), and only an object that is there
    and has a sane size. The storage already refused a body of another length than its URL was made for; this is a
    second line. The picture is copied to a key of its own, which nobody can write to: the URL of the upload works for
    a while after the confirmation, and a file under a key never changes (0039). The picture on its way stays: a
    confirmation that is asked again (the answer was lost) finds it, and the bucket drops it after a day."""

    def __init__(
        self, unit_of_work: Callable[[], UnitOfWork], storage: AvatarStorage, now: Callable[[], datetime]
    ) -> None:
        self._unit_of_work = unit_of_work
        self._storage = storage
        self._now = now

    async def __call__(self, user_id: UUID, key: str) -> Profile:
        if key != pending_key(user_id):
            raise InvalidAvatar("key", "this picture is not yours")
        size = await self._storage.object_size(key)
        if size is None or not 0 < size <= MAX_AVATAR_SIZE:
            raise AvatarNotUploaded
        avatar_key = f"{user_id}/{uuid7()}"
        await self._storage.copy(key, avatar_key)
        try:
            async with self._unit_of_work() as work:
                profile = await work.profiles.find(user_id, lock=True) or Profile.first(user_id, self._now())
                changed = profile.with_avatar(avatar_key)
                await work.profiles.save(changed)
                await work.commit()
        except Exception:
            await self._delete_unused(avatar_key)  # nothing points to the copy, and every failed try would leave one
            raise
        if profile.avatar_key is not None:
            await self._delete_old(profile.avatar_key)
        return changed

    async def _delete_unused(self, key: str) -> None:
        try:
            await self._storage.delete(key)
        except StorageUnavailable:
            log.warning("the copy %s of a picture that was not made the avatar could not be deleted", key)

    async def _delete_old(self, key: str) -> None:
        """Nothing points to the picture the user had before. The new avatar is set already, so a storage that cannot
        delete it is only logged: the user has what they asked for."""
        try:
            await self._storage.delete(key)
        except StorageUnavailable:
            log.warning("the old avatar %s could not be deleted", key)
