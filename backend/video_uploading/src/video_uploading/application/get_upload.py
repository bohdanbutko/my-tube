from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from video_uploading.application.errors import UploadNotFound
from video_uploading.application.ports import ObjectStorage, UnitOfWork, UploadedPart
from video_uploading.domain.upload import UploadStatus


@dataclass(frozen=True)
class UploadProgress:
    status: UploadStatus
    part_size: int
    parts_count: int
    uploaded: list[UploadedPart]


class GetUpload:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork], storage: ObjectStorage):
        self._unit_of_work = unit_of_work
        self._storage = storage

    async def __call__(self, author_id: UUID, video_id: UUID) -> UploadProgress:
        async with self._unit_of_work() as unit_of_work:
            upload = await unit_of_work.uploads.find(video_id)
        if upload is None or upload.author_id != author_id:
            raise UploadNotFound
        uploaded = await self._storage.uploaded_parts(upload.object_key, upload.storage_upload_id)
        return UploadProgress(upload.status, upload.part_size, upload.parts_count, uploaded)
