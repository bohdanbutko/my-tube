from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from video_uploading.application.errors import UploadNotFound
from video_uploading.application.limits import UploadLimits
from video_uploading.application.ports import ObjectStorage, SignedPart, UnitOfWork
from video_uploading.domain.errors import InvalidParts
from video_uploading.domain.upload import UploadStatus


@dataclass(frozen=True)
class SignedParts:
    parts: list[SignedPart]
    expires_at: datetime


class SignParts:
    def __init__(
        self,
        unit_of_work: Callable[[], UnitOfWork],
        storage: ObjectStorage,
        now: Callable[[], datetime],
        limits: UploadLimits,
    ):
        self._unit_of_work = unit_of_work
        self._storage = storage
        self._now = now
        self._limits = limits

    async def __call__(self, author_id: UUID, video_id: UUID, numbers: list[int]) -> SignedParts:
        if not numbers or len(numbers) > self._limits.max_parts_per_request or len(set(numbers)) != len(numbers):
            raise InvalidParts(f"ask for 1 to {self._limits.max_parts_per_request} different parts at a time")
        async with self._unit_of_work() as unit_of_work:
            upload = await unit_of_work.uploads.find(video_id)
        if upload is None or upload.author_id != author_id or upload.status == UploadStatus.CANCELLED:
            raise UploadNotFound
        parts = [
            self._storage.sign_part(
                upload.object_key,
                upload.storage_upload_id,
                number,
                upload.length_of_part(number),
                self._limits.part_url_lifetime,
            )
            for number in numbers
        ]
        return SignedParts(parts, self._now() + self._limits.part_url_lifetime)
