from collections.abc import Callable
from uuid import UUID

from video_uploading.application.errors import UploadIncomplete, UploadNotFound
from video_uploading.application.ports import ObjectStorage, UnitOfWork, UploadedPart
from video_uploading.domain.events import VideoUploaded
from video_uploading.domain.upload import Upload, UploadStatus


class CompleteUpload:
    """The client says it sent every part. The service does not take its word: it looks at what the storage has."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], storage: ObjectStorage):
        self._unit_of_work = unit_of_work
        self._storage = storage

    async def __call__(self, author_id: UUID, video_id: UUID) -> None:
        async with self._unit_of_work() as unit_of_work:
            upload = await unit_of_work.uploads.find(video_id)
        if upload is None or upload.author_id != author_id:
            raise UploadNotFound
        if upload.status == UploadStatus.CONFIRMED:
            return  # asked again: the answer is the same, and nobody is told twice

        await self._finish_in_storage(upload)

        async with self._unit_of_work() as unit_of_work:
            # Locked: two calls at the same moment both finish the upload in the storage, but only the first one
            # confirms it and writes the event; the second one finds it confirmed.
            locked = await unit_of_work.uploads.find(video_id, lock=True)
            if locked is not None and locked.status != UploadStatus.CONFIRMED:
                await unit_of_work.uploads.update(locked.confirm())
                unit_of_work.events.add(VideoUploaded.of(locked))
                await unit_of_work.commit()

    async def _finish_in_storage(self, upload: Upload) -> None:
        try:
            parts = await self._storage.uploaded_parts(upload.object_key, upload.storage_upload_id)
            self._check(upload, parts)
            await self._storage.complete_multipart_upload(upload.object_key, upload.storage_upload_id, parts)
        except UploadNotFound:
            # The storage forgets an upload when it is finished. If the object is there, an earlier call finished it
            # and then failed before it could confirm it (or a call at the same moment did): go on to confirm it.
            if await self._storage.object_size(upload.object_key) != upload.size:
                raise

    @staticmethod
    def _check(upload: Upload, parts: list[UploadedPart]) -> None:
        sizes = {part.number: part.size for part in parts}
        missing = [
            number for number in range(1, upload.parts_count + 1) if sizes.get(number) != upload.length_of_part(number)
        ]
        if missing:
            raise UploadIncomplete(missing)
