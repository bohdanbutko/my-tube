from typing import Self

from mytube_common.outbox import OutboxEvents, save_event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from auth.adapters.outbound.postgres.events import to_message
from auth.adapters.outbound.postgres.repository import (
    PostgresAccountRepository,
    PostgresAttemptCounters,
    PostgresPasswordResetTokenRepository,
    PostgresRefreshTokenRepository,
)
from auth.domain.events import DomainEvent


class PostgresUnitOfWork:
    """One database transaction: the data and the events of the outbox are saved together or not at all."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._session = sessions()
        self.accounts = PostgresAccountRepository(self._session)
        self.refresh_tokens = PostgresRefreshTokenRepository(self._session)
        self.password_reset_tokens = PostgresPasswordResetTokenRepository(self._session)
        self.attempts = PostgresAttemptCounters(self._session)
        self.events = OutboxEvents[DomainEvent]()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        await self._session.close()  # a transaction that was not committed is rolled back here

    async def commit(self) -> None:
        for event in self.events.collected:
            topic, envelope = to_message(event)
            await save_event(self._session, topic, envelope)
        await self._session.commit()
