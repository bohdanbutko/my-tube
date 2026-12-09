from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from video_uploading.domain.details import Description, Title
from video_uploading.domain.errors import InvalidParts

MIN_PART_SIZE = 5 * 1024 * 1024  # S3: every part but the last is at least 5 MiB
MAX_PARTS = 10_000  # S3: an upload has at most 10,000 parts


class UploadStatus(StrEnum):
    STARTED = "started"
    CONFIRMED = "confirmed"  # the file is whole in the storage and the next services were told
    CANCELLED = "cancelled"  # the author gave it up; the record stays for the count of the day, then it is forgotten


def part_size_for(size: int, preferred: int) -> int:
    """The preferred size of a part, or a larger one when the file would otherwise need more parts than S3 allows."""
    return max(preferred, -(-size // MAX_PARTS))


@dataclass(frozen=True)
class Upload:
    """A video file on its way to the storage in parts (0036). The service chooses the size of a part."""

    id: UUID  # the id of the video
    author_id: UUID
    title: Title
    description: Description
    content_type: str
    size: int
    part_size: int
    storage_upload_id: str
    status: UploadStatus
    created_at: datetime
    retry_requests: int = 0  # how many times the author asked for the processing again
    last_retry_requested_at: datetime | None = None

    @property
    def object_key(self) -> str:
        # no name that came from the user is used in a key
        return f"{self.id}/source"

    @property
    def parts_count(self) -> int:
        return -(-self.size // self.part_size)

    def confirm(self) -> Upload:
        return replace(self, status=UploadStatus.CONFIRMED)

    def cancel(self) -> Upload:
        return replace(self, status=UploadStatus.CANCELLED)

    def retries_within(self, at: datetime, window: timedelta) -> int:
        """The requests to process again that count now: those of the window that the last request began. A video that
        failed again a day later is a new case, and an author must not be shut out of it for ever."""
        if self.last_retry_requested_at is None or at - self.last_retry_requested_at >= window:
            return 0
        return self.retry_requests

    def retry_requested(self, at: datetime, window: timedelta) -> Upload:
        return replace(self, retry_requests=self.retries_within(at, window) + 1, last_retry_requested_at=at)

    def length_of_part(self, number: int) -> int:
        """The exact length of a part: the storage is told to accept no other, and the last part has what is left."""
        if not 1 <= number <= self.parts_count:
            raise InvalidParts(f"the upload has parts 1 to {self.parts_count}, not {number}")
        if number < self.parts_count:
            return self.part_size
        return self.size - (self.parts_count - 1) * self.part_size
