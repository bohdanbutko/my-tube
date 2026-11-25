from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from in_memory import InMemoryVideoPages

from video_catalog.application.queries.get_video_page import GetVideoPage, GetVideoPageHandler, VideoNotFound, VideoPage
from video_catalog.domain.player_data import Rendition

VIDEO_ID = UUID("0191a0de-0000-7000-8000-000000000001")
PAGE = VideoPage(
    video_id=VIDEO_ID,
    title="Cats",
    description="Two cats",
    author_id=UUID("0191a0de-0000-7000-8000-0000000000aa"),
    ready_at=datetime(2026, 10, 29, 12, 0, tzinfo=UTC),
    duration_seconds=12.5,
    bucket="processed-videos",
    master_playlist_key=f"{VIDEO_ID}/hls/master.m3u8",
    preview_key=f"{VIDEO_ID}/preview.jpg",
    renditions=(Rendition("360p", 640, 360, 928_000, f"{VIDEO_ID}/hls/360p/index.m3u8"),),
)


async def test_the_page_of_a_video_that_is_shown_is_what_the_read_model_has_of_it():
    assert await GetVideoPageHandler(InMemoryVideoPages([PAGE]))(GetVideoPage(VIDEO_ID)) == PAGE


async def test_a_video_the_read_model_does_not_show_is_not_found():
    with pytest.raises(VideoNotFound):
        await GetVideoPageHandler(InMemoryVideoPages([PAGE]))(GetVideoPage(uuid7()))
