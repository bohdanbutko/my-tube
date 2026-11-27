import asyncio
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import (
    NOW,
    PASSWORD,
    FakeAccessTokens,
    FakePasswordHasher,
    FakeServiceClients,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)
from mytube_common.http import register_validation_error_handler

from auth.adapters.inbound.http.service import create_service_router
from auth.application.register_account import RegisterAccount
from auth.application.service_tokens import IssueServiceToken, LookUpEmail

CREDENTIALS = {"client_id": "notification", "client_secret": "its-secret"}


@pytest.fixture
def tokens() -> FakeAccessTokens:
    return FakeAccessTokens()


@pytest.fixture
def client(tokens: FakeAccessTokens) -> TestClient:
    database = InMemoryDatabase()
    app = FastAPI()
    register_validation_error_handler(app)
    app.include_router(
        create_service_router(
            IssueServiceToken(FakeServiceClients({"notification": "its-secret"}), tokens),
            LookUpEmail(lambda: InMemoryUnitOfWork(database), tokens),
        )
    )
    test_client = TestClient(app)
    test_client.account_id = asyncio.run(  # ty: ignore[unresolved-attribute]
        RegisterAccount(lambda: InMemoryUnitOfWork(database), FakePasswordHasher(), lambda: NOW)(
            "ada@example.com", PASSWORD
        )
    )
    return test_client


def bearer(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


def test_a_service_swaps_its_secret_for_a_token_that_reads_an_email(client: TestClient):
    response = client.post("/service-token", json=CREDENTIALS)

    assert response.status_code == 200
    body = response.json()
    assert (body["token_type"], body["expires_in"]) == ("Bearer", 900)
    email = client.get(f"/accounts/{client.account_id}/email", headers=bearer(body["access_token"]))  # ty: ignore[unresolved-attribute]
    assert (email.status_code, email.json()) == (200, {"email": "ada@example.com"})


@pytest.mark.parametrize("secret", ["wrong", ""])
def test_a_wrong_secret_gets_a_401_without_a_token(client: TestClient, secret: str):
    response = client.post("/service-token", json={**CREDENTIALS, "client_secret": secret})

    assert response.status_code == 401
    assert "access_token" not in response.text


def test_without_a_service_token_the_email_is_not_given(client: TestClient, tokens: FakeAccessTokens):
    url = f"/accounts/{client.account_id}/email"  # ty: ignore[unresolved-attribute]
    users_token = tokens.issue(client.account_id).value  # ty: ignore[unresolved-attribute]

    for headers in ({}, bearer("garbage"), bearer(users_token)):
        response = client.get(url, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert "ada@example.com" not in response.text


def test_an_account_that_does_not_exist_is_a_404(client: TestClient):
    token = client.post("/service-token", json=CREDENTIALS).json()["access_token"]

    assert client.get(f"/accounts/{uuid4()}/email", headers=bearer(token)).status_code == 404
