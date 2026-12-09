from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from video_uploading.adapters.outbound.postgres.tables import uploads
from video_uploading.domain.details import Description, Title
from video_uploading.domain.upload import Upload, UploadStatus


class PostgresUploadRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, upload: Upload) -> None:
        await self._session.execute(
            insert(uploads).values(
                id=upload.id,
                author_id=upload.author_id,
                title=upload.title.value,
                description=upload.description.value,
                content_type=upload.content_type,
                size=upload.size,
                part_size=upload.part_size,
                storage_upload_id=upload.storage_upload_id,
                status=upload.status.value,
                created_at=upload.created_at,
            )
        )

    async def update(self, upload: Upload) -> None:
        await self._session.execute(
            update(uploads)
            .where(uploads.c.id == upload.id)
            .values(
                status=upload.status.value,
                retry_requests=upload.retry_requests,
                last_retry_requested_at=upload.last_retry_requested_at,
            )
        )

    async def count_by_author(
        self, author_id: UUID, since: datetime | None = None, status: UploadStatus | None = None
    ) -> int:
        query = select(func.count()).select_from(uploads).where(uploads.c.author_id == author_id)
        if since is not None:
            query = query.where(uploads.c.created_at >= since)
        if status is not None:
            query = query.where(uploads.c.status == status.value)
        return (await self._session.execute(query)).scalar_one()

    async def delete(self, video_id: UUID) -> None:
        await self._session.execute(delete(uploads).where(uploads.c.id == video_id))

    async def delete_started_before(self, moment: datetime) -> int:
        result = await self._session.execute(
            delete(uploads).where(uploads.c.status == UploadStatus.STARTED.value, uploads.c.created_at < moment)
        )
        return result.rowcount  # ty: ignore[unresolved-attribute]

    async def find(self, video_id: UUID, lock: bool = False) -> Upload | None:
        query = select(uploads).where(uploads.c.id == video_id)
        if lock:
            query = query.with_for_update()  # FOR UPDATE: held until the transaction ends
        row = (await self._session.execute(query)).mappings().first()
        if row is None:
            return None
        return Upload(
            id=row["id"],
            author_id=row["author_id"],
            title=Title(row["title"]),
            description=Description(row["description"]),
            content_type=row["content_type"],
            size=row["size"],
            part_size=row["part_size"],
            storage_upload_id=row["storage_upload_id"],
            status=UploadStatus(row["status"]),
            created_at=row["created_at"],
            retry_requests=row["retry_requests"],
            last_retry_requested_at=row["last_retry_requested_at"],
        )
