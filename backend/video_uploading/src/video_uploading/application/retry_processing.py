from collections.abc import Callable
from uuid import UUID

from video_uploading.application.errors import QuotaExceeded, UploadNotFound
from video_uploading.application.limits import UploadLimits
from video_uploading.application.ports import UnitOfWork
from video_uploading.domain.events import ProcessingRetryRequested
from video_uploading.domain.upload import UploadStatus


class RetryProcessing:
    """The author of a video asks for its processing again. This service only tells the others: whether the video may be
    done again is for `video_processing` to decide, as it knows why the video failed."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], limits: UploadLimits):
        self._unit_of_work = unit_of_work
        self._limits = limits

    async def __call__(self, author_id: UUID, video_id: UUID) -> None:
        async with self._unit_of_work() as unit_of_work:
            upload = await unit_of_work.uploads.find(video_id)
            if upload is None or upload.author_id != author_id or upload.status != UploadStatus.CONFIRMED:
                raise UploadNotFound
            if upload.retry_requests >= self._limits.max_retry_requests:
                raise QuotaExceeded
            await unit_of_work.uploads.update(upload.retry_requested())
            unit_of_work.events.add(ProcessingRetryRequested(video_id))
            await unit_of_work.commit()
