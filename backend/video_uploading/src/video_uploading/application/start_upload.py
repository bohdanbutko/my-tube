from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid7

from video_uploading.application.limits import UploadLimits
from video_uploading.application.ports import ObjectStorage, UnitOfWork
from video_uploading.domain.details import Description, Title
from video_uploading.domain.errors import InvalidUpload
from video_uploading.domain.upload import Upload, UploadStatus, part_size_for


@dataclass(frozen=True)
class StartedUpload:
    video_id: UUID
    part_size: int
    parts_count: int


class StartUpload:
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

    async def __call__(
        self, author_id: UUID, title: str, description: str, content_type: str, size: int
    ) -> StartedUpload:
        valid_title, valid_description = Title(title), Description(description)  # invalid input stops here
        if content_type not in self._limits.content_types:
            raise InvalidUpload("content_type", "this kind of file is not accepted")
        if not 1 <= size <= self._limits.max_size:
            raise InvalidUpload("size", f"a file has 1 to {self._limits.max_size} bytes")

        video_id = uuid7()
        upload = Upload(
            id=video_id,
            author_id=author_id,
            title=valid_title,
            description=valid_description,
            content_type=content_type,
            size=size,
            part_size=part_size_for(size, self._limits.preferred_part_size),
            storage_upload_id="",  # given by the storage below
            status=UploadStatus.STARTED,
            created_at=self._now(),
        )
        # The storage goes first: if the database then fails, what is left is a multipart upload nobody uses, which
        # the lifecycle rule of the bucket aborts. The other order would leave a record that has no upload to continue.
        storage_upload_id = await self._storage.start_multipart_upload(upload.object_key, content_type)
        upload = replace(upload, storage_upload_id=storage_upload_id)
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.uploads.add(upload)
            await unit_of_work.commit()
        return StartedUpload(video_id, upload.part_size, upload.parts_count)
