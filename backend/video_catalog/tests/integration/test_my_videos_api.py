from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryMyVideos
from mytube_common.auth import JwtVerifier
from mytube_common.http import create_current_account
from mytube_common.testing.auth import SigningKey, verifier_with

from video_catalog.application.queries.get_my_videos import GetMyVideosHandler, MyVideo
from video_catalog.domain.video import VideoStatus
from video_catalog.presentation.http.my_videos import create_my_videos_router

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
ME, SOMEBODY = uuid4(), uuid4()


def video(number: int, status: VideoStatus = VideoStatus.UPLOADED) -> MyVideo:
    ready = status == VideoStatus.READY
    return MyVideo(
        video_id=UUID(f"0191a0de-0000-7000-8000-{number:012d}"),
        title=f"Video {number}",
        status=status,
        uploaded_at=NOW + timedelta(minutes=number),
        bucket="processed-videos" if ready else None,
        preview_key=f"{number}/preview.jpg" if ready else None,
        duration_seconds=12.5 if ready else None,
        failure_reason="not_a_video" if status == VideoStatus.FAILED else None,
        retryable=False if status == VideoStatus.FAILED else None,
    )


def client_with(verifier: JwtVerifier, *videos: tuple[UUID, MyVideo]) -> TestClient:
    app = FastAPI()
    app.include_router(
        create_my_videos_router(create_current_account(verifier), GetMyVideosHandler(InMemoryMyVideos(list(videos))))
    )
    return TestClient(app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_an_author_gets_their_videos_with_the_status_and_what_exists_of_each():
    key = SigningKey()
    client = client_with(
        verifier_with(key),
        (ME, video(1, VideoStatus.READY)),
        (ME, video(2)),
        (ME, video(3, VideoStatus.FAILED)),
        (SOMEBODY, video(4)),
    )

    response = client.get("/me/videos", headers=bearer(key.token(ME)))

    assert response.status_code == 200
    items = response.json()["items"]
    assert [(i["title"], i["status"]) for i in items] == [
        ("Video 3", "failed"),
        ("Video 2", "uploaded"),
        ("Video 1", "ready"),
    ]
    assert (items[0]["failure_reason"], items[0]["retryable"]) == ("not_a_video", False)
    assert items[1]["retryable"] is None
    assert items[1]["preview"] is None
    assert items[2]["preview"] == {"bucket": "processed-videos", "key": "1/preview.jpg"}
    assert items[2]["duration_seconds"] == 12.5


def test_the_cursor_of_a_page_gives_the_next_one_until_the_end():
    key = SigningKey()
    client = client_with(verifier_with(key), *((ME, video(n)) for n in range(1, 6)))

    titles, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        body = client.get("/me/videos", params=params, headers=bearer(key.token(ME))).json()
        titles += [i["title"] for i in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break

    assert titles == ["Video 5", "Video 4", "Video 3", "Video 2", "Video 1"]


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer garbage"}],
    ids=["no-token", "not-a-bearer-token", "not-a-token"],
)
def test_without_a_valid_token_the_answer_is_401(headers: dict[str, str]):
    response = client_with(verifier_with(SigningKey()), (ME, video(1))).get("/me/videos", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_when_the_keys_of_auth_cannot_be_had_the_answer_is_503_not_401():
    key = SigningKey()

    response = client_with(verifier_with(key, down=True)).get("/me/videos", headers=bearer(key.token(ME)))

    assert response.status_code == 503


@pytest.mark.parametrize("params", [{"cursor": "not-a-cursor"}, {"limit": 0}, {"limit": 101}])
def test_a_request_that_makes_no_sense_is_refused_with_422(params: dict):
    key = SigningKey()

    response = client_with(verifier_with(key)).get("/me/videos", params=params, headers=bearer(key.token(ME)))

    assert response.status_code == 422
