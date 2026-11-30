from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from notification.adapters.outbound.postgres.tables import INBOX_CHANNEL, notifications, reset_emails, videos
from notification.application.ports import InboxEntry
from notification.domain.video_record import Outcome, VideoRecord


class PostgresVideoRecords:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, video_id: UUID) -> VideoRecord:
        # One statement makes the row when nobody has mentioned the video yet (two events at the same moment cannot both
        # make it), and the lock makes the next change of the same video wait until this transaction ends.
        await self._session.execute(insert(videos).values(video_id=video_id).on_conflict_do_nothing())
        row = (
            (await self._session.execute(select(videos).where(videos.c.video_id == video_id).with_for_update()))
            .mappings()
            .one()
        )
        return VideoRecord(
            video_id=row["video_id"],
            author_id=row["author_id"],
            title=row["title"],
            outcome=Outcome(row["outcome"]) if row["outcome"] else None,
            failure_reason=row["failure_reason"],
            failure_message=row["failure_message"],
            emailed=Outcome(row["emailed"]) if row["emailed"] else None,
            announced=Outcome(row["announced"]) if row["announced"] else None,
        )

    async def save(self, record: VideoRecord) -> None:
        values = {
            "author_id": record.author_id,
            "title": record.title,
            "outcome": record.outcome.value if record.outcome else None,
            "failure_reason": record.failure_reason,
            "failure_message": record.failure_message,
            "emailed": record.emailed.value if record.emailed else None,
            "announced": record.announced.value if record.announced else None,
        }
        statement = insert(videos).values(video_id=record.video_id, **values)
        await self._session.execute(statement.on_conflict_do_update(index_elements=[videos.c.video_id], set_=values))


class PostgresInbox:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user_id: UUID, video_id: UUID, kind: str, title: str, message: str | None) -> None:
        await self._session.execute(
            insert(notifications).values(user_id=user_id, video_id=video_id, kind=kind, title=title, message=message)
        )
        # Delivered when the transaction commits (a rolled back entry wakes nobody); the streams are in another process.
        await self._session.execute(text("SELECT pg_notify(:channel, '')"), {"channel": INBOX_CHANNEL})

    async def delete_before(self, moment: datetime) -> int:
        result = await self._session.execute(delete(notifications).where(notifications.c.created_at < moment))
        return result.rowcount  # ty: ignore[unresolved-attribute]

    async def after(self, user_id: UUID, after_id: int, limit: int) -> list[InboxEntry]:
        query = (
            select(notifications)
            .where(notifications.c.user_id == user_id, notifications.c.id > after_id)
            .order_by(notifications.c.id)
            .limit(limit)
        )
        rows = (await self._session.execute(query)).mappings()
        return [
            InboxEntry(row["id"], row["user_id"], row["video_id"], row["kind"], row["title"], row["message"])
            for row in rows
        ]

    async def latest_id(self, user_id: UUID) -> int:
        query = select(func.max(notifications.c.id)).where(notifications.c.user_id == user_id)
        return (await self._session.execute(query)).scalar_one() or 0


class PostgresResetEmails:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def first_time(self, event_id: UUID) -> bool:
        statement = (
            insert(reset_emails).values(event_id=event_id).on_conflict_do_nothing().returning(reset_emails.c.event_id)
        )
        return (await self._session.execute(statement)).first() is not None
