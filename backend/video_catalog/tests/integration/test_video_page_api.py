from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryVideoPages
from mytube_common.http import create_current_account
from mytube_common.testing.auth import SigningKey, verifier_with

from video_catalog.application.queries.get_video_page import GetVideoPageHandler, VideoPage
from video_catalog.domain.player_data import Rendition
from video_catalog.presentation.http.video_page import create_video_page_router

pytestmark = pytest.mark.integration

VIDEO_ID = UUID("0191a0de-0000-7000-8000-000000000001")
AUTHOR = UUID("0191a0de-0000-7000-8000-0000000000aa")
KEY = SigningKey()
PAGE = VideoPage(
    video_id=VIDEO_ID,
    title="Cats",
    description="Two cats",
    author_id=AUTHOR,
    ready_at=datetime(2026, 10, 29, 12, 0, tzinfo=UTC),
    duration_seconds=12.5,
    bucket="processed-videos",
    master_playlist_key=f"{VIDEO_ID}/hls/master.m3u8",
    preview_key=f"{VIDEO_ID}/preview.jpg",
    renditions=(Rendition("360p", 640, 360, 928_000, f"{VIDEO_ID}/hls/360p/index.m3u8"),),
)


def make_client(headers: dict[str, str]) -> TestClient:
    app = FastAPI()
    pages = GetVideoPageHandler(InMemoryVideoPages([PAGE]))
    app.include_router(create_video_page_router(create_current_account(verifier_with(KEY)), pages))
    return TestClient(app, headers=headers)


@pytest.fixture
def client() -> TestClient:
    return make_client({"Authorization": f"Bearer {KEY.token(AUTHOR)}"})


def test_the_page_has_everything_to_show_and_to_play_the_video(client: TestClient):
    response = client.get(f"/videos/{VIDEO_ID}")

    assert response.status_code == 200
    assert response.json() == {
        "video_id": str(VIDEO_ID),
        "title": "Cats",
        "description": "Two cats",
        "author_id": str(AUTHOR),
        "ready_at": "2026-10-29T12:00:00Z",
        "duration_seconds": 12.5,
        "preview": {"bucket": "processed-videos", "key": f"{VIDEO_ID}/preview.jpg"},
        "playback": {
            "bucket": "processed-videos",
            "master_playlist_key": f"{VIDEO_ID}/hls/master.m3u8",
            "renditions": [
                {
                    "name": "360p",
                    "width": 640,
                    "height": 360,
                    "bitrate": 928_000,
                    "playlist_key": f"{VIDEO_ID}/hls/360p/index.m3u8",
                }
            ],
        },
    }


@pytest.mark.parametrize(
    ("path", "status"),
    [("/videos/0191a0de-0000-7000-8000-000000000002", 404), ("/videos/not-an-id", 422)],
    ids=["unknown-video", "not-an-id"],
)
def test_a_video_that_is_not_there_is_a_404_and_something_that_is_not_an_id_is_a_422(
    client: TestClient, path: str, status: int
):
    assert client.get(path).status_code == status


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer garbage"}],
    ids=["no-token", "not-a-bearer-token", "not-a-token"],
)
def test_without_a_valid_token_the_page_is_a_401(headers: dict[str, str]):
    assert make_client(headers).get(f"/videos/{VIDEO_ID}").status_code == 401
