from collections.abc import Callable
from uuid import UUID

from notification.application.messages import email_for, explanation, reset_email
from notification.application.ports import Mailer, UnitOfWork
from notification.domain.video_record import Outcome, VideoRecord


class Notifications:
    """What the events of the other services mean for the authors: it remembers what each event tells, and when the
    author, the title, and the result of a video are known, tells the author in the application (an entry in the inbox,
    which the real-time stream carries to the open pages) and, when the address of the author is known too, by email.
    Each result is told once in each way.

    The two are separate transactions, so a mail server that is down does not hold back the entry in the application.
    The email is sent before the video is marked as emailed, in the same transaction, so a crash in between sends it
    again (at least once) and never loses it.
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
            await self._email(video_id)

    async def email_changed(self, user_id: UUID, email: str) -> None:
        """The user has a new address: it is the one from now on, as the first one was (and what waited gets it)."""
        await self.user_registered(user_id, email)

    async def password_reset_requested(self, event_id: UUID, email: str, link: str) -> None:
        """Emails the link to set a new password to the address that is in the event (not the directory: the event is
        the word of `auth`, and the link must reach whoever `auth` meant). Once for each event; at least once, like the
        other emails: the note that the event was handled is saved after the email is sent, in one transaction."""
        async with self._unit_of_work() as work:
            if not await work.reset_emails.first_time(event_id):
                return
            subject, body = reset_email(link)
            await self._mailer.send(email, subject, body)
            await work.commit()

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
        await self._announce(video_id)
        await self._email(video_id)

    async def _announce(self, video_id: UUID) -> None:
        async with self._unit_of_work() as work:
            record = await work.videos.get(video_id)
            if not record.can_be_announced() or record.author_id is None or record.title is None:
                return
            kind = "video_ready" if record.outcome == Outcome.READY else "video_failed"
            message = explanation(record) if record.outcome == Outcome.FAILED else None
            await work.inbox.add(record.author_id, video_id, kind, record.title, message)
            await work.videos.save(record.with_announcement())
            await work.commit()

    async def _email(self, video_id: UUID) -> None:
        async with self._unit_of_work() as work:
            record = await work.videos.get(video_id)
            if not record.can_be_emailed() or record.author_id is None:
                return
            email = await work.emails.find(record.author_id)
            if email is None:
                return
            subject, body = email_for(record)
            await self._mailer.send(email, subject, body)
            await work.videos.save(record.with_email_sent())
            await work.commit()
