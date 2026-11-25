from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from notification.adapters.outbound.postgres.tables import emails, videos
from notification.domain.video_record import Outcome, VideoRecord


class PostgresEmailDirectory:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def remember(self, user_id: UUID, email: str) -> None:
        statement = insert(emails).values(user_id=user_id, email=email)
        await self._session.execute(
            statement.on_conflict_do_update(index_elements=[emails.c.user_id], set_={"email": email})
        )

    async def find(self, user_id: UUID) -> str | None:
        return (
            await self._session.execute(select(emails.c.email).where(emails.c.user_id == user_id))
        ).scalar_one_or_none()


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
            notified=Outcome(row["notified"]) if row["notified"] else None,
        )

    async def save(self, record: VideoRecord) -> None:
        values = {
            "author_id": record.author_id,
            "title": record.title,
            "outcome": record.outcome.value if record.outcome else None,
            "failure_reason": record.failure_reason,
            "failure_message": record.failure_message,
            "notified": record.notified.value if record.notified else None,
        }
        statement = insert(videos).values(video_id=record.video_id, **values)
        await self._session.execute(statement.on_conflict_do_update(index_elements=[videos.c.video_id], set_=values))

    async def waiting_for(self, author_id: UUID) -> list[UUID]:
        query = select(videos.c.video_id).where(
            videos.c.author_id == author_id,
            videos.c.outcome.is_not(None),
            text("outcome IS DISTINCT FROM notified"),
        )
        return list((await self._session.execute(query)).scalars())
