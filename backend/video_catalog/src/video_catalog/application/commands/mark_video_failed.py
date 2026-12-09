import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from video_catalog.application.commands.change_video import change_video
from video_catalog.application.ports import UnitOfWork
from video_catalog.domain.errors import InvalidTransition

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MarkVideoFailed:
    video_id: UUID
    reason: str
    message: str
    at: datetime | None = None  # the time of the event


class MarkVideoFailedHandler:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, command: MarkVideoFailed) -> None:
        try:
            await change_video(
                self._unit_of_work,
                command.video_id,
                lambda video: video.mark_failed(command.reason, command.message, command.at),
            )
        except InvalidTransition:
            log.warning("the video %s is ready: its failure (%s) is ignored", command.video_id, command.reason)
