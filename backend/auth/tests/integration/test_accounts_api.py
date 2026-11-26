from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import (
    LIMITS_OUT_OF_THE_WAY,
    NOW,
    PASSWORD,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)
from mytube_common.http import register_validation_error_handler

from auth.adapters.inbound.http.accounts import create_accounts_router
from auth.adapters.inbound.http.limits import register_too_many_attempts_handler
from auth.application.attempt_limits import AttemptLimiter, LimitedRegisterAccount
from auth.application.ports import Limit
from auth.application.register_account import RegisterAccount


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def client(database: InMemoryDatabase) -> TestClient:
    return make_client(database, LIMITS_OUT_OF_THE_WAY)


def make_client(database: InMemoryDatabase, limit: Limit) -> TestClient:
    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    limiter = AttemptLimiter(unit_of_work, lambda: NOW)
    register_account = LimitedRegisterAccount(
        RegisterAccount(unit_of_work, FakePasswordHasher(), lambda: NOW), limiter, limit
    )
    app = FastAPI()
    register_validation_error_handler(app)
    register_too_many_attempts_handler(app)
    app.include_router(create_accounts_router(register_account))
    return TestClient(app)


def test_signing_up_creates_the_account_and_returns_its_id(client: TestClient, database: InMemoryDatabase):
    response = client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})

    assert response.status_code == 201
    (account_id,) = database.accounts
    assert response.json() == {"id": str(account_id)}


def test_a_taken_email_is_a_conflict(client: TestClient):
    body = {"email": "ada@example.com", "password": PASSWORD}
    client.post("/accounts", json=body)

    response = client.post("/accounts", json=body | {"email": "ADA@example.com"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"email": "not-an-email", "password": PASSWORD}, "email"),
        ({"email": "ada@example.com", "password": "short"}, "password"),
    ],
)
def test_invalid_input_names_the_field_and_never_echoes_the_password(client: TestClient, body: dict, field: str):
    response = client.post("/accounts", json=body)

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["loc"] == ["body", field]
    assert body["password"] not in response.text


def test_a_body_that_is_not_what_the_api_expects_is_rejected_without_echoing_the_password(client: TestClient):
    response = client.post("/accounts", json={"email": "ada@example.com", "password": 12345678})

    assert response.status_code == 422
    assert "12345678" not in response.text


def test_too_many_sign_ups_from_one_address_get_a_429_that_says_when_to_come_back(database: InMemoryDatabase):
    client = make_client(database, Limit(2, timedelta(minutes=15), timedelta(minutes=15)))
    for number in range(2):
        client.post("/accounts", json={"email": f"user{number}@example.com", "password": PASSWORD})

    response = client.post("/accounts", json={"email": "one-more@example.com", "password": PASSWORD})

    assert response.status_code == 429
    assert response.headers["retry-after"] == "900"
    assert len(database.accounts) == 2
