import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import NOW, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.adapters.inbound.http.accounts import create_accounts_router
from auth.adapters.inbound.http.errors import register_error_handlers
from auth.application.register_account import RegisterAccount

PASSWORD = "correct horse battery"


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def client(database: InMemoryDatabase) -> TestClient:
    register_account = RegisterAccount(lambda: InMemoryUnitOfWork(database), FakePasswordHasher(), lambda: NOW)
    app = FastAPI()
    register_error_handlers(app)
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
