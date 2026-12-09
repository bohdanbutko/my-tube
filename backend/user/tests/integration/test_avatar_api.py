import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryAvatarStorage, InMemoryDatabase, InMemoryUnitOfWork
from mytube_common.http import create_current_account
from mytube_common.testing.auth import SigningKey, verifier_with

from user.adapters.inbound.http.avatar import create_avatar_router
from user.application.confirm_avatar import ConfirmAvatar
from user.application.create_profile import CreateProfile
from user.application.start_avatar_upload import StartAvatarUpload

pytestmark = pytest.mark.integration

ADA = uuid4()
NOW = datetime(2026, 11, 26, tzinfo=UTC)


class Service:
    def __init__(self) -> None:
        self.database, self.key, self.storage = InMemoryDatabase(), SigningKey(), InMemoryAvatarStorage()
        work = lambda: InMemoryUnitOfWork(self.database)  # noqa: E731
        app = FastAPI()
        app.include_router(
            create_avatar_router(
                create_current_account(verifier_with(self.key)),
                StartAvatarUpload(self.storage),
                ConfirmAvatar(work, self.storage, lambda: NOW),
                "avatars",
            )
        )
        self.client = TestClient(app)
        asyncio.run(CreateProfile(work, lambda: NOW)(ADA))

    def post(self, path: str, body: dict, account: UUID | None = ADA):
        headers = {"Authorization": f"Bearer {self.key.token(account)}"} if account else {}
        return self.client.post(path, json=body, headers=headers)


@pytest.fixture
def service() -> Service:
    return Service()


def test_the_upload_url_is_given_for_the_place_of_the_user_and_the_avatar_is_set_when_it_is_confirmed(service: Service):
    started = service.post("/profile/avatar", {"content_type": "image/png", "size": 1000})

    assert started.status_code == 201
    upload = started.json()
    assert upload["key"] == f"pending/{ADA}"
    assert upload["headers"] == {"Content-Type": "image/png"}

    service.storage.objects[upload["key"]] = 1000
    confirmed = service.post("/profile/avatar/confirm", {"key": upload["key"]})

    assert confirmed.status_code == 200
    assert confirmed.json()["avatar"] is not None


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"content_type": "text/html", "size": 10}, "content_type"),
        ({"content_type": "image/png", "size": 10**9}, "size"),
    ],
    ids=["kind", "size"],
)
def test_a_picture_that_is_not_allowed_is_refused_before_anything_is_sent(service: Service, body: dict, field: str):
    response = service.post("/profile/avatar", body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


def test_confirming_a_picture_that_was_not_sent_is_409(service: Service):
    response = service.post("/profile/avatar/confirm", {"key": f"pending/{ADA}"})

    assert response.status_code == 409


def test_confirming_a_key_of_another_user_is_refused(service: Service):
    response = service.post("/profile/avatar/confirm", {"key": f"pending/{uuid4()}"})

    assert response.status_code == 422


def test_a_storage_that_is_down_is_503(service: Service):
    service.storage.down = True

    assert service.post("/profile/avatar/confirm", {"key": f"pending/{ADA}"}).status_code == 503


@pytest.mark.parametrize("path", ["/profile/avatar", "/profile/avatar/confirm"])
def test_without_a_token_the_answer_is_401(service: Service, path: str):
    assert service.post(path, {}, account=None).status_code == 401
