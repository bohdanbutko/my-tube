from collections.abc import Callable
from uuid import UUID

from video_uploading.application.errors import UploadAlreadySent, UploadNotFound
from video_uploading.application.ports import ObjectStorage, UnitOfWork
from video_uploading.domain.upload import UploadStatus


class CancelUpload:
    """The author gives up an upload that is not sent: the storage drops its parts and the upload is marked cancelled,
    so it no longer takes a place among the open ones. The record stays for the count of the day (a start and a cancel,
    again and again, must not be a way round the limit) and is forgotten with the abandoned ones.

    The row is locked while the storage is asked, and so is it by `CompleteUpload`: a confirmation at the same moment
    is either finished before this (409) or comes after it (404), never in the middle. The storage goes first: if the
    record cannot be saved after that, the author asks again, and a storage that has forgotten the upload is the same
    answer as one that has just dropped it."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], storage: ObjectStorage):
        self._unit_of_work = unit_of_work
        self._storage = storage

    async def __call__(self, author_id: UUID, video_id: UUID) -> None:
        async with self._unit_of_work() as unit_of_work:
            upload = await unit_of_work.uploads.find(video_id, lock=True)
            if upload is None or upload.author_id != author_id:
                raise UploadNotFound
            if upload.status == UploadStatus.CANCELLED:
                return  # asked again: the answer is the same
            if upload.status != UploadStatus.STARTED:
                raise UploadAlreadySent
            try:
                await self._storage.abort_multipart_upload(upload.object_key, upload.storage_upload_id)
            except UploadNotFound:
                pass  # already gone from the storage
            await unit_of_work.uploads.update(upload.cancel())
            await unit_of_work.commit()
