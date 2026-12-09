from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class UploadLimits:
    """What the service accepts; the values are settings."""

    max_size: int  # bytes
    preferred_part_size: int  # bytes
    content_types: frozenset[str]
    max_parts_per_request: int
    part_url_lifetime: timedelta
    max_open_uploads: int  # of an author: started and not yet sent
    max_uploads_per_day: int  # of an author
    max_retry_requests: int  # for one video, within `retry_window`
    retry_window: timedelta
    open_upload_age: timedelta  # an upload open for longer has lost its parts in the storage: it takes no place
