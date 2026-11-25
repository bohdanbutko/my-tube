from collections.abc import Callable
from uuid import UUID

from notification.application.messages import email_for
from notification.application.ports import Mailer, UnitOfWork
from notification.domain.video_record import VideoRecord


class Notifications:
    """What the events of the other services mean for the authors: it remembers what each event tells, and when the
    author, the title, the result, and the email address of the author are all known, sends the email, once for each
    result.

    The email is sent before the video is marked as told, in the same transaction, so a crash in between sends it again
    (at least once) and never loses it.
    """

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], mailer: Mailer) -> None:
        self._unit_of_work = unit_of_work
        self._mailer = mailer

    async def user_registered(self, user_id: UUID, email: str) -> None:
        async with self._unit_of_work() as work:
            await work.emails.remember(user_id, email)
            waiting = await work.videos.waiting_for(user_id)
            await work.commit()
        for video_id in waiting:  # their author had no address until now
            await self._deliver(video_id)

    async def video_uploaded(self, video_id: UUID, author_id: UUID, title: str) -> None:
        await self._learn(video_id, lambda record: record.with_upload(author_id, title))

    async def video_ready(self, video_id: UUID) -> None:
        await self._learn(video_id, lambda record: record.with_ready())

    async def video_failed(self, video_id: UUID, reason: str, message: str) -> None:
        await self._learn(video_id, lambda record: record.with_failure(reason, message))

    async def _learn(self, video_id: UUID, change: Callable[[VideoRecord], VideoRecord]) -> None:
        async with self._unit_of_work() as work:
            await work.videos.save(change(await work.videos.get(video_id)))
            await work.commit()
        await self._deliver(video_id)

    async def _deliver(self, video_id: UUID) -> None:
        async with self._unit_of_work() as work:
            record = await work.videos.get(video_id)
            if not record.can_be_told() or record.author_id is None:
                return
            email = await work.emails.find(record.author_id)
            if email is None:
                return
            subject, body = email_for(record)
            await self._mailer.send(email, subject, body)
            await work.videos.save(record.told())
            await work.commit()
