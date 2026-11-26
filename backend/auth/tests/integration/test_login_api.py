import asyncio
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import (
    LIMITS_OUT_OF_THE_WAY,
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
from auth.adapters.inbound.http.login import create_login_router
from auth.application.attempt_limits import AttemptLimiter, LimitedLogin
from auth.application.login import Login
from auth.application.ports import Limit
from auth.application.register_account import RegisterAccount


def make_client(cookie_secure: bool = True, email_limit: Limit = LIMITS_OUT_OF_THE_WAY) -> TestClient:
    database, hasher = InMemoryDatabase(), FakePasswordHasher()
    register_account = RegisterAccount(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)
    login = LimitedLogin(
        Login(lambda: InMemoryUnitOfWork(database), hasher, FakeAccessTokens(), lambda: NOW, REFRESH_LIFETIME),
        AttemptLimiter(lambda: InMemoryUnitOfWork(database), lambda: NOW),
        email_limit,
        LIMITS_OUT_OF_THE_WAY,
    )
    app = FastAPI()
    register_validation_error_handler(app)
    register_too_many_attempts_handler(app)
    app.include_router(create_login_router(login, cookie_secure, REFRESH_LIFETIME))
    client = TestClient(app, base_url="https://testserver")
    asyncio.run(register_account("ada@example.com", PASSWORD))
    return client


def test_a_login_returns_the_access_token_in_the_body_and_the_refresh_token_in_a_cookie_only():
    client = make_client()

    response = client.post("/login", json={"email": "ada@example.com", "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert (body["token_type"], body["expires_in"]) == ("Bearer", 900)
    refresh_token = response.cookies["refresh_token"]
    assert refresh_token not in response.text
    cookie = response.headers["set-cookie"].lower()
    for attribute in ("httponly", "secure", "samesite=strict", f"max-age={int(REFRESH_LIFETIME.total_seconds())}"):
        assert attribute in cookie


def test_the_cookie_is_not_marked_secure_when_the_service_is_told_so_for_plain_http_development():
    client = make_client(cookie_secure=False)

    response = client.post("/login", json={"email": "ada@example.com", "password": PASSWORD})

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" not in cookie


@pytest.mark.parametrize(
    "body",
    [
        {"email": "ada@example.com", "password": "wrong password here"},
        {"email": "nobody@example.com", "password": PASSWORD},
        {"email": "not-an-email", "password": PASSWORD},
    ],
)
def test_every_kind_of_wrong_credentials_gets_the_same_answer_and_no_cookie(body: dict):
    client = make_client()

    response = client.post("/login", json=body)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}
    assert "set-cookie" not in response.headers


def test_a_body_of_the_wrong_shape_is_rejected_without_echoing_the_password():
    client = make_client()

    response = client.post("/login", json={"email": "ada@example.com", "password": 12345678})

    assert response.status_code == 422
    assert "12345678" not in response.text


def test_after_too_many_wrong_passwords_even_the_right_one_gets_a_429_without_a_cookie():
    client = make_client(email_limit=Limit(2, timedelta(minutes=15), timedelta(minutes=15)))
    for _ in range(2):
        client.post("/login", json={"email": "ada@example.com", "password": "wrong password here"})

    response = client.post("/login", json={"email": "ada@example.com", "password": PASSWORD})

    assert response.status_code == 429
    assert response.headers["retry-after"] == "900"
    assert "set-cookie" not in response.headers
