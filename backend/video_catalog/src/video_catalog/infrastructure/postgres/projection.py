from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from video_catalog.domain.video import Video
from video_catalog.infrastructure.postgres.tables import videos


class VideosTableProjection:
    """The table `videos`, the read side of the catalog: one row per video with its present state, written from the
    events in the same transaction that stores them. The feed, the page, and "my videos" read it and nothing else."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def update(self, video: Video) -> None:
        columns = _columns(video)
        await self._session.execute(
            insert(videos)
            .values(video_id=video.video_id, **columns)
            .on_conflict_do_update(index_elements=[videos.c.video_id], set_=columns)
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
        "failure_retryable": video.failure_retryable,
    }
