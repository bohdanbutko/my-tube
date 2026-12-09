import asyncio
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import (
    NOW,
    PASSWORD,
    REFRESH_LIFETIME,
    FakeAccessTokens,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)
from mytube_common.http import register_validation_error_handler

from auth.adapters.inbound.http.account import create_account_router
from auth.adapters.inbound.http.limits import register_too_many_attempts_handler
from auth.application.attempt_limits import AttemptLimiter, LimitedChangeEmail, LimitedChangePassword
from auth.application.change_email import ChangeEmail
from auth.application.change_password import ChangePassword
from auth.application.login import Login
from auth.application.ports import Limit
from auth.application.register_account import RegisterAccount

NEW_PASSWORD = "a brand new password"


class Service:
    """The router on the in-memory doubles, with Ada registered and an access token of hers."""

    def __init__(self) -> None:
        self.database, self.hasher = InMemoryDatabase(), FakePasswordHasher()
        tokens = FakeAccessTokens()
        self.login = Login(self._work, self.hasher, tokens, lambda: NOW, REFRESH_LIFETIME)
        self.register = RegisterAccount(self._work, self.hasher, lambda: NOW)
        app = FastAPI()
        register_validation_error_handler(app)
        register_too_many_attempts_handler(app)
        limiter, limit = AttemptLimiter(self._work, lambda: NOW), Limit(3, timedelta(minutes=15), timedelta(minutes=15))
        router = create_account_router(
            LimitedChangePassword(ChangePassword(self._work, self.hasher, lambda: NOW), limiter, limit),
            LimitedChangeEmail(ChangeEmail(self._work, self.hasher, lambda: NOW), limiter, limit),
            tokens,
        )
        app.include_router(router)
        self.client = TestClient(app)
        self.ada = asyncio.run(self.register("ada@example.com", PASSWORD))
        self.headers = {"Authorization": f"Bearer {tokens.issue(self.ada).value}"}

    def _work(self) -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(self.database)


@pytest.fixture
def service() -> Service:
    return Service()


def test_the_password_is_changed_with_the_current_one_and_every_session_ends(service: Service):
    asyncio.run(service.login("ada@example.com", PASSWORD))

    response = service.client.post(
        "/account/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=service.headers,
    )

    assert response.status_code == 204
    assert all(token.revoked_at == NOW for token in service.database.refresh_tokens.values())
    assert asyncio.run(service.login("ada@example.com", NEW_PASSWORD))


def test_the_email_is_changed_with_the_password(service: Service):
    response = service.client.post(
        "/account/email", json={"password": PASSWORD, "new_email": "ada@lovelace.test"}, headers=service.headers
    )

    assert response.status_code == 204
    assert asyncio.run(service.login("ada@lovelace.test", PASSWORD))


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/account/password", {"current_password": "not the password", "new_password": NEW_PASSWORD}),
        ("/account/email", {"password": "not the password", "new_email": "new@example.com"}),
    ],
    ids=["password", "email"],
)
def test_a_wrong_current_password_is_403_and_not_401_so_a_client_does_not_take_it_for_an_expired_token(
    service: Service, path: str, body: dict
):
    response = service.client.post(path, json=body, headers=service.headers)

    assert response.status_code == 403


@pytest.mark.parametrize("path", ["/account/password", "/account/email"])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}, {"Authorization": "Basic abc"}])
def test_without_a_valid_access_token_the_answer_is_401(service: Service, path: str, headers: dict):
    response = service.client.post(path, json={}, headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/account/password", {"current_password": PASSWORD, "new_password": "short"}),
        ("/account/email", {"password": PASSWORD, "new_email": "not-an-email"}),
    ],
    ids=["short-password", "bad-email"],
)
def test_input_that_cannot_be_valid_is_422_and_the_password_is_not_echoed(service: Service, path: str, body: dict):
    response = service.client.post(path, json=body, headers=service.headers)

    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_an_email_of_another_account_is_409(service: Service):
    asyncio.run(service.register("grace@example.com", PASSWORD))

    response = service.client.post(
        "/account/email", json={"password": PASSWORD, "new_email": "grace@example.com"}, headers=service.headers
    )

    assert response.status_code == 409


def test_too_many_wrong_passwords_lock_the_changes_and_the_right_one_is_then_refused_too(service: Service):
    for _ in range(3):
        wrong = service.client.post(
            "/account/password",
            headers=service.headers,
            json={"current_password": "not the password", "new_password": NEW_PASSWORD},
        )
        assert wrong.status_code == 403

    for path, body in (
        ("/account/password", {"current_password": PASSWORD, "new_password": NEW_PASSWORD}),
        ("/account/email", {"password": PASSWORD, "new_email": "new@example.com"}),
    ):
        refused = service.client.post(path, headers=service.headers, json=body)
        assert refused.status_code == 429, path
        assert int(refused.headers["retry-after"]) > 0
