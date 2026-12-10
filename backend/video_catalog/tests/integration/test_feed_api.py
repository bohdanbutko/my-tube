from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryFeed
from mytube_common.http import create_current_account
from mytube_common.testing.auth import SigningKey, verifier_with

from video_catalog.application.queries.get_feed import FeedItem, GetFeedHandler
from video_catalog.presentation.http.feed import create_feed_router

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
AUTHOR = UUID("0191a0de-0000-7000-8000-0000000000aa")
KEY = SigningKey()
SIGNED_IN = {"Authorization": f"Bearer {KEY.token(AUTHOR)}"}


def item(number: int) -> FeedItem:
    return FeedItem(
        video_id=UUID(f"0191a0de-0000-7000-8000-{number:012d}"),
        title=f"Video {number}",
        author_id=AUTHOR,
        bucket="processed-videos",
        preview_key=f"{number}/preview.jpg",
        master_playlist_key=f"{number}/hls/master.m3u8",
        duration_seconds=12.5,
        ready_at=NOW + timedelta(minutes=number),
    )


def client_with(*numbers: int, headers: dict[str, str] = SIGNED_IN) -> TestClient:
    app = FastAPI()
    feed = GetFeedHandler(InMemoryFeed([item(n) for n in numbers]))
    app.include_router(create_feed_router(create_current_account(verifier_with(KEY)), feed))
    return TestClient(app, headers=headers)


def test_the_feed_shows_what_a_screen_needs_of_each_video():
    response = client_with(1).get("/videos")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "video_id": str(item(1).video_id),
                "title": "Video 1",
                "author_id": str(AUTHOR),
                "preview": {"bucket": "processed-videos", "key": "1/preview.jpg"},
                "master_playlist_key": "1/hls/master.m3u8",
                "duration_seconds": 12.5,
                "ready_at": "2026-10-29T12:01:00Z",
            }
        ],
        "next_cursor": None,
    }


def test_the_cursor_of_a_page_gives_the_next_one_until_the_end():
    client = client_with(1, 2, 3, 4, 5)

    titles, cursor = [], None
    while True:
        response = client.get("/videos", params={"limit": 2, **({"cursor": cursor} if cursor else {})})
        titles += [i["title"] for i in response.json()["items"]]
        cursor = response.json()["next_cursor"]
        if cursor is None:
            break

    assert titles == ["Video 5", "Video 4", "Video 3", "Video 2", "Video 1"]


@pytest.mark.parametrize(
    "params",
    [{"cursor": "not-a-cursor"}, {"cursor": "e30"}, {"limit": 0}, {"limit": 101}, {"limit": "many"}],
    ids=["garbage-cursor", "cursor-without-fields", "limit-zero", "limit-over-the-maximum", "limit-not-a-number"],
)
def test_a_request_that_makes_no_sense_is_refused_with_422(params: dict):
    assert client_with(1).get("/videos", params=params).status_code == 422


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer garbage"}],
    ids=["no-token", "not-a-bearer-token", "not-a-token"],
)
def test_without_a_valid_token_the_feed_is_a_401(headers: dict[str, str]):
    response = client_with(1, headers=headers).get("/videos")

    assert response.status_code == 401
