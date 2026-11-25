from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from notification.adapters.outbound.postgres.repositories import PostgresInbox
from notification.application.ports import InboxEntry


class PostgresInboxReader:
    """The inbox for a stream that stays open for hours: each look is its own short transaction, so no connection is
    held between two looks."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def after(self, user_id: UUID, after_id: int, limit: int) -> list[InboxEntry]:
        async with self._sessions() as session:
            return await PostgresInbox(session).after(user_id, after_id, limit)

    async def latest_id(self, user_id: UUID) -> int:
        async with self._sessions() as session:
            return await PostgresInbox(session).latest_id(user_id)
