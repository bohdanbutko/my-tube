from collections.abc import Callable
from uuid import UUID

from video_catalog.application.ports import UnitOfWork
from video_catalog.domain.video import Video


async def change_video(
    unit_of_work: Callable[[], UnitOfWork], video_id: UUID, change: Callable[[Video], Video]
) -> None:
    """The part every command shares: load the video, change it, save it, commit."""
    async with unit_of_work() as work:
        video = await work.videos.get(video_id)
        await work.videos.save(change(video))
        await work.commit()
