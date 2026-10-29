from typing import Protocol
from uuid import UUID

from video_catalog.domain.video import Video


class VideoRepository(Protocol):
    async def get(self, video_id: UUID) -> Video:
        """The video for a change. One that nobody has mentioned yet comes back new, and changes to one video do not
        overlap: it is held until the unit of work ends."""
        ...

    async def save(self, video: Video) -> None: ...
