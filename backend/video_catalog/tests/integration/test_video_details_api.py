import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fake_auth import SigningKey, verifier_with
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from video_catalog.application.commands.change_video_details import ChangeVideoDetailsHandler
from video_catalog.application.commands.register_uploaded_video import (
    RegisterUploadedVideo,
    RegisterUploadedVideoHandler,
)
from video_catalog.presentation.http.authentication import create_current_account
from video_catalog.presentation.http.video_details import create_video_details_router

pytestmark = pytest.mark.integration

AUTHOR, SOMEBODY = uuid4(), uuid4()
VIDEO = UUID(int=1)


class Service:
    def __init__(self) -> None:
        self.database = InMemoryDatabase()
        self.key = SigningKey()
        work = lambda: InMemoryUnitOfWork(self.database)  # noqa: E731
        app = FastAPI()
        app.include_router(
            create_video_details_router(
                create_current_account(verifier_with(self.key)), ChangeVideoDetailsHandler(work)
            )
        )
        self.client = TestClient(app)
        asyncio.run(
            RegisterUploadedVideoHandler(work)(
                RegisterUploadedVideo(VIDEO, AUTHOR, "A title", "A text", datetime(2026, 11, 25, tzinfo=UTC))
            )
        )

    def put(self, account: UUID | None, path: str = f"/videos/{VIDEO}/details", **body):
        headers = {"Authorization": f"Bearer {self.key.token(account)}"} if account else {}
        return self.client.put(
            path, json={"title": "A better title", "description": "A better text", **body}, headers=headers
        )


@pytest.fixture
def service() -> Service:
    return Service()


def test_the_author_changes_the_title_and_the_description(service: Service):
    response = service.put(AUTHOR)

    assert response.status_code == 204
    video = service.database.videos[VIDEO]
    assert (video.title, video.description) == ("A better title", "A better text")


def test_somebody_else_is_refused_with_403_and_nothing_changes(service: Service):
    response = service.put(SOMEBODY)

    assert response.status_code == 403
    assert service.database.videos[VIDEO].title == "A title"


def test_a_video_nobody_knows_is_404(service: Service):
    assert service.put(AUTHOR, path=f"/videos/{UUID(int=99)}/details").status_code == 404


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}], ids=["no-token", "not-a-token"])
def test_without_a_valid_token_the_answer_is_401(service: Service, headers: dict):
    response = service.client.put(f"/videos/{VIDEO}/details", json={"title": "x", "description": ""}, headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("body", "field"),
    [({"title": "   "}, "title"), ({"title": "x" * 101}, "title"), ({"description": "x" * 5001}, "description")],
    ids=["blank-title", "long-title", "long-description"],
)
def test_a_text_that_cannot_be_kept_is_422_and_names_the_field(service: Service, body: dict, field: str):
    response = service.put(AUTHOR, **body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert service.database.videos[VIDEO].title == "A title"
