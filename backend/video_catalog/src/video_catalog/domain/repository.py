from typing import Protocol
from uuid import UUID

from video_catalog.domain.video import Video


class VideoRepository(Protocol):
    async def get(self, video_id: UUID) -> Video:
        """The video for a change, from its events. One that nobody has mentioned yet comes back new."""
        ...

    async def save(self, video: Video) -> None:
        """Stores the new events of the video. Raises `ConcurrentChange` when somebody stored events of the video
        since it was loaded: nothing is saved then."""
        ...
