from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from video_uploading.adapters.outbound.postgres.repository import PostgresUploadRepository


class PostgresUnitOfWork:
    """One database transaction: the changes are saved together or not at all."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._session = sessions()
        self.uploads = PostgresUploadRepository(self._session)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exception) -> None:
        await self._session.close()  # a transaction that was not committed is rolled back here

    async def commit(self) -> None:
        await self._session.commit()
