from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from video_catalog.application.commands.change_video import change_video
from video_catalog.application.ports import UnitOfWork


@dataclass(frozen=True)
class RestartProcessing:
    video_id: UUID


class RestartProcessingHandler:
    """The processing of a video that failed is done again at the request of its author (I-34). The author and the
    right to ask were checked by `video_uploading`; whether the video can be helped is for the video to say."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, command: RestartProcessing) -> None:
        await change_video(self._unit_of_work, command.video_id, lambda video: video.restart_processing())
