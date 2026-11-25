from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from video_catalog.domain.video import PlayerData, Rendition, Video, VideoStatus
from video_catalog.infrastructure.postgres.tables import videos


class PostgresVideoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, video_id: UUID) -> Video:
        # One statement makes the row when nobody has mentioned the video yet (two events at the same moment cannot both
        # make it), and the lock makes the next change of the same video wait until this transaction ends.
        await self._session.execute(
            insert(videos).values(video_id=video_id, status=VideoStatus.UPLOADED.value).on_conflict_do_nothing()
        )
        query = select(videos).where(videos.c.video_id == video_id).with_for_update()
        return _video((await self._session.execute(query)).mappings().one())

    async def save(self, video: Video) -> None:
        await self._session.execute(update(videos).where(videos.c.video_id == video.video_id).values(**_columns(video)))


def _video(row: Mapping[str, Any]) -> Video:
    player_data = None
    if row["master_playlist_key"] is not None:
        player_data = PlayerData(
            bucket=row["bucket"],
            master_playlist_key=row["master_playlist_key"],
            preview_key=row["preview_key"],
            duration_seconds=row["duration_seconds"],
            renditions=tuple(Rendition(**rendition) for rendition in row["renditions"]),
        )
    return Video(
        video_id=row["video_id"],
        status=VideoStatus(row["status"]),
        author_id=row["author_id"],
        title=row["title"],
        description=row["description"],
        player_data=player_data,
        uploaded_at=row["uploaded_at"],
        ready_at=row["ready_at"],
        failure_reason=row["failure_reason"],
        failure_message=row["failure_message"],
    )


def _columns(video: Video) -> dict[str, Any]:
    data = video.player_data
    return {
        "status": video.status.value,
        "author_id": video.author_id,
        "title": video.title,
        "description": video.description,
        "bucket": data.bucket if data else None,
        "master_playlist_key": data.master_playlist_key if data else None,
        "preview_key": data.preview_key if data else None,
        "duration_seconds": data.duration_seconds if data else None,
        "renditions": [vars(rendition) for rendition in data.renditions] if data else None,
        "uploaded_at": video.uploaded_at,
        "ready_at": video.ready_at,
        "failure_reason": video.failure_reason,
        "failure_message": video.failure_message,
    }
