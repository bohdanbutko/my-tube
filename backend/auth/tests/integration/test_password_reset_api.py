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

from auth.adapters.inbound.http.limits import register_too_many_attempts_handler
from auth.adapters.inbound.http.password_reset import create_password_reset_router
from auth.application.attempt_limits import AttemptLimiter, LimitedPasswordReset
from auth.application.login import Login
from auth.application.ports import Limit
from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset
from auth.application.reset_password import ResetPassword
from auth.domain.events import PasswordResetRequested

NEW_PASSWORD = "a brand new password"


class Service:
    """The router on the in-memory doubles, with Ada registered."""

    def __init__(self) -> None:
        self.database, hasher = InMemoryDatabase(), FakePasswordHasher()
        self.login = Login(self._work, hasher, FakeAccessTokens(), lambda: NOW, REFRESH_LIFETIME)
        app = FastAPI()
        register_validation_error_handler(app)
        register_too_many_attempts_handler(app)
        request = RequestPasswordReset(self._work, lambda: NOW, timedelta(minutes=30), "http://x/reset")
        limited = LimitedPasswordReset(
            request,
            AttemptLimiter(self._work, lambda: NOW),
            address_limit=Limit(3, timedelta(minutes=15), timedelta(minutes=15)),
            email_limit=Limit(100, timedelta(minutes=15), timedelta(minutes=15)),
        )
        router = create_password_reset_router(limited, ResetPassword(self._work, hasher, lambda: NOW))
        app.include_router(router)
        self.client = TestClient(app)
        asyncio.run(RegisterAccount(self._work, hasher, lambda: NOW)("ada@example.com", PASSWORD))

    def _work(self) -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(self.database)

    def secret(self) -> str:
        (event,) = [e for e in self.database.events if isinstance(e, PasswordResetRequested)]
        return event.reset_link.split("token=")[1]


@pytest.fixture
def service() -> Service:
    return Service()


@pytest.mark.parametrize("email", ["ada@example.com", "nobody@example.com", "not-an-email"])
def test_asking_for_a_link_is_answered_the_same_for_every_email(service: Service, email: str):
    response = service.client.post("/password-reset", json={"email": email})

    assert (response.status_code, response.content) == (202, b"")


def test_the_link_sets_a_new_password_once(service: Service):
    service.client.post("/password-reset", json={"email": "ada@example.com"})
    body = {"token": service.secret(), "new_password": NEW_PASSWORD}

    first = service.client.post("/password-reset/confirm", json=body)
    second = service.client.post("/password-reset/confirm", json=body)

    assert (first.status_code, second.status_code) == (204, 400)
    assert asyncio.run(service.login("ada@example.com", NEW_PASSWORD))


def test_a_link_nobody_issued_is_400(service: Service):
    response = service.client.post("/password-reset/confirm", json={"token": "garbage", "new_password": NEW_PASSWORD})

    assert response.status_code == 400


def test_a_short_new_password_is_422_and_neither_it_nor_the_secret_is_echoed(service: Service):
    service.client.post("/password-reset", json={"email": "ada@example.com"})
    secret = service.secret()

    response = service.client.post("/password-reset/confirm", json={"token": secret, "new_password": "short"})

    assert response.status_code == 422
    assert secret not in response.text and "short" not in response.text


def test_an_address_that_asks_for_links_too_often_gets_a_429_with_the_time_to_wait(service: Service):
    for _ in range(3):
        assert service.client.post("/password-reset", json={"email": "nobody@example.com"}).status_code == 202

    refused = service.client.post("/password-reset", json={"email": "ada@example.com"})

    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0
    assert not [e for e in service.database.events if isinstance(e, PasswordResetRequested)]  # nothing was made
