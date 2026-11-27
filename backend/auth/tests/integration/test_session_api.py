import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import (
    LIMITS_OUT_OF_THE_WAY,
    NOW,
    PASSWORD,
    REFRESH_GRACE,
    REFRESH_LIFETIME,
    FakeAccessTokens,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)
from mytube_common.http import register_validation_error_handler

from auth.adapters.inbound.http.limits import register_too_many_attempts_handler
from auth.adapters.inbound.http.login import create_login_router
from auth.adapters.inbound.http.session import create_session_router
from auth.application.attempt_limits import AttemptLimiter, LimitedLogin, LimitedRefresh
from auth.application.login import Login
from auth.application.logout import Logout
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount


class Clock:
    def __init__(self) -> None:
        self.moment = NOW

    def __call__(self) -> datetime:
        return self.moment


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(clock: Clock) -> TestClient:
    database, hasher, access_tokens = InMemoryDatabase(), FakePasswordHasher(), FakeAccessTokens()

    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    now = clock

    limiter = AttemptLimiter(unit_of_work, now)
    login = LimitedLogin(
        Login(unit_of_work, hasher, access_tokens, now, REFRESH_LIFETIME),
        limiter,
        LIMITS_OUT_OF_THE_WAY,
        LIMITS_OUT_OF_THE_WAY,
    )
    app = FastAPI()
    register_validation_error_handler(app)
    register_too_many_attempts_handler(app)
    app.include_router(create_login_router(login, True, REFRESH_LIFETIME))
    refresh_access_token = LimitedRefresh(
        RefreshAccessToken(unit_of_work, access_tokens, now, REFRESH_LIFETIME, REFRESH_GRACE),
        limiter,
        LIMITS_OUT_OF_THE_WAY,
    )
    app.include_router(create_session_router(refresh_access_token, Logout(unit_of_work, now), True, REFRESH_LIFETIME))
    asyncio.run(RegisterAccount(unit_of_work, hasher, now)("ada@example.com", PASSWORD))
    return TestClient(app, base_url="https://testserver")


def log_in(client: TestClient) -> None:
    assert client.post("/login", json={"email": "ada@example.com", "password": PASSWORD}).status_code == 200


def test_the_refresh_cookie_gives_a_new_access_token(client: TestClient):
    log_in(client)

    response = client.post("/refresh")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "Bearer"


def test_a_refresh_sets_a_new_refresh_cookie_and_the_old_one_is_taken_for_theft(client: TestClient, clock: Clock):
    log_in(client)
    old_cookie = client.cookies["refresh_token"]

    client.post("/refresh")
    new_cookie = client.cookies["refresh_token"]
    clock.moment += REFRESH_GRACE + timedelta(seconds=1)
    client.cookies.set("refresh_token", old_cookie)
    replayed = client.post("/refresh")
    client.cookies.set("refresh_token", new_cookie)
    after_the_theft = client.post("/refresh")

    assert new_cookie != old_cookie
    assert replayed.status_code == after_the_theft.status_code == 401


def test_a_second_tab_that_sends_the_same_cookie_a_moment_later_gets_its_own_cookie_and_stays_signed_in(
    client: TestClient,
):
    log_in(client)
    shared_cookie = client.cookies["refresh_token"]
    first_tab = client.post("/refresh")
    client.cookies.clear()
    client.cookies.set("refresh_token", shared_cookie)
    second_tab = client.post("/refresh")

    assert first_tab.status_code == second_tab.status_code == 200
    first_cookie, second_cookie = first_tab.cookies["refresh_token"], second_tab.cookies["refresh_token"]
    assert len({shared_cookie, first_cookie, second_cookie}) == 3
    for cookie in (first_cookie, second_cookie):
        client.cookies.clear()
        client.cookies.set("refresh_token", cookie)
        assert client.post("/refresh").status_code == 200


def test_a_refresh_without_the_cookie_or_with_a_token_nobody_issued_is_refused_and_the_cookie_is_dropped(
    client: TestClient,
):
    without_cookie = client.post("/refresh")
    client.cookies.set("refresh_token", "a-secret-nobody-was-given")
    unknown = client.post("/refresh")

    assert without_cookie.status_code == unknown.status_code == 401
    assert without_cookie.json() == unknown.json() == {"detail": "Invalid refresh token"}
    assert "max-age=0" in unknown.headers["set-cookie"].lower()  # the browser forgets the useless cookie


def test_logging_out_clears_the_cookie_and_ends_the_refreshing(client: TestClient):
    log_in(client)
    refresh_cookie = client.cookies["refresh_token"]

    logged_out = client.post("/logout")
    client.cookies.set("refresh_token", refresh_cookie)  # a copy of the cookie that was stolen before the logout
    after = client.post("/refresh")

    assert logged_out.status_code == 204
    cookie = logged_out.headers["set-cookie"].lower()
    assert "max-age=0" in cookie
    assert "httponly" in cookie
    assert after.status_code == 401


def test_logging_out_without_a_cookie_is_no_error(client: TestClient):
    assert client.post("/logout").status_code == 204
