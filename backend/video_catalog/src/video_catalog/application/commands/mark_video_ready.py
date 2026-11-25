from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from video_catalog.application.commands.change_video import change_video
from video_catalog.application.ports import UnitOfWork
from video_catalog.domain.player_data import PlayerData


@dataclass(frozen=True)
class MarkVideoReady:
    video_id: UUID
    player_data: PlayerData
    ready_at: datetime  # the time of the event


class MarkVideoReadyHandler:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, command: MarkVideoReady) -> None:
        await change_video(
            self._unit_of_work, command.video_id, lambda video: video.mark_ready(command.player_data, command.ready_at)
        )
