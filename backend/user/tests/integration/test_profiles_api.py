import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fake_auth import SigningKey, verifier_with
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import InMemoryDatabase, InMemoryUnitOfWork

from user.adapters.inbound.http.authentication import create_current_account
from user.adapters.inbound.http.profiles import create_profiles_router
from user.application.change_profile import ChangeProfile
from user.application.create_profile import CreateProfile
from user.application.get_profile import GetProfile

pytestmark = pytest.mark.integration

ADA, GRACE = uuid4(), uuid4()
NOW = datetime(2026, 11, 26, tzinfo=UTC)


class Service:
    def __init__(self) -> None:
        self.database, self.key = InMemoryDatabase(), SigningKey()
        work = lambda: InMemoryUnitOfWork(self.database)  # noqa: E731
        app = FastAPI()
        app.include_router(
            create_profiles_router(
                create_current_account(verifier_with(self.key)),
                GetProfile(work),
                ChangeProfile(work, lambda: NOW),
                "avatars",
            )
        )
        self.client = TestClient(app)
        for user in (ADA, GRACE):
            asyncio.run(CreateProfile(work, lambda: NOW)(user))

    def put(self, account: UUID | None, **body):
        headers = {"Authorization": f"Bearer {self.key.token(account)}"} if account else {}
        return self.client.put("/profile", json={"display_name": "Ada", "bio": "Hello.", **body}, headers=headers)


@pytest.fixture
def service() -> Service:
    return Service()


def test_a_profile_is_public_and_shows_the_name_the_bio_and_no_avatar_yet(service: Service):
    response = service.client.get(f"/profiles/{ADA}")  # no token

    assert response.status_code == 200
    assert response.json() == {
        "user_id": str(ADA),
        "display_name": f"user-{ADA.hex[-6:]}",
        "bio": "",
        "avatar": None,
    }


def test_a_profile_nobody_made_is_404(service: Service):
    assert service.client.get(f"/profiles/{uuid4()}").status_code == 404


def test_the_user_changes_their_own_profile_and_only_that_one(service: Service):
    response = service.put(ADA)

    assert response.status_code == 200
    assert response.json()["display_name"] == "Ada"
    assert service.client.get(f"/profiles/{ADA}").json()["bio"] == "Hello."
    assert service.client.get(f"/profiles/{GRACE}").json()["display_name"].startswith("user-")  # not hers to touch


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}], ids=["no-token", "not-a-token"])
def test_without_a_valid_token_the_answer_is_401(service: Service, headers: dict):
    response = service.client.put("/profile", json={"display_name": "x", "bio": ""}, headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"display_name": "  "}, "display_name"),
        ({"display_name": "x" * 51}, "display_name"),
        ({"bio": "x" * 501}, "bio"),
    ],
    ids=["blank-name", "long-name", "long-bio"],
)
def test_a_text_that_cannot_be_kept_is_422_and_names_the_field(service: Service, body: dict, field: str):
    response = service.put(ADA, **body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
