from collections.abc import Callable
from uuid import UUID

from video_catalog.application.ports import UnitOfWork
from video_catalog.domain.errors import ConcurrentChange
from video_catalog.domain.video import Video

MAX_ATTEMPTS = 5


async def change_video(
    unit_of_work: Callable[[], UnitOfWork], video_id: UUID, change: Callable[[Video], Video]
) -> None:
    """The part every command shares: load the video, change it, save it, commit.

    When the video was changed by somebody else in between (`ConcurrentChange`) it is decided again from what is stored
    now, a few times: the second of two events that came at once ends up after the first, and neither is lost.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            async with unit_of_work() as work:
                video = await work.videos.get(video_id)
                await work.videos.save(change(video))
                await work.commit()
            return
        except ConcurrentChange:
            if attempt == MAX_ATTEMPTS:
                raise
