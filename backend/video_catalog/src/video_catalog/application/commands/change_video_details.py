from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from video_catalog.application.commands.change_video import change_video
from video_catalog.application.ports import UnitOfWork


@dataclass(frozen=True)
class ChangeVideoDetails:
    video_id: UUID
    actor_id: UUID  # who asks: only the author may
    title: str
    description: str


class ChangeVideoDetailsHandler:
    """Raises `UnknownVideo`, `NotTheAuthor`, or `InvalidDetails` (from the aggregate); nothing is changed then."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, command: ChangeVideoDetails) -> None:
        await change_video(
            self._unit_of_work,
            command.video_id,
            lambda video: video.change_details(command.actor_id, command.title, command.description),
        )
