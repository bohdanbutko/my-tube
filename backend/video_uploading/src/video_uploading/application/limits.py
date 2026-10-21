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
