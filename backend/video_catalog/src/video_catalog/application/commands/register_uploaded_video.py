from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from video_catalog.application.commands.change_video import change_video
from video_catalog.application.ports import UnitOfWork


@dataclass(frozen=True)
class RegisterUploadedVideo:
    video_id: UUID
    author_id: UUID
    title: str
    description: str
    uploaded_at: datetime


class RegisterUploadedVideoHandler:
    def __init__(self, unit_of_work: Callable[[], UnitOfWork]) -> None:
        self._unit_of_work = unit_of_work

    async def __call__(self, command: RegisterUploadedVideo) -> None:
        await change_video(
            self._unit_of_work,
            command.video_id,
            lambda video: video.register_upload(
                command.author_id, command.title, command.description, command.uploaded_at
            ),
        )
