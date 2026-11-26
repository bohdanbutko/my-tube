import pytest
from db_helpers import rows
from fastapi.testclient import TestClient
from in_memory import PASSWORD
from joserfc import jwt as joserfc_jwt
from joserfc.jwk import KeySet
from sqlalchemy.ext.asyncio import AsyncEngine

from auth.adapters.outbound.postgres.tables import accounts, outbox, refresh_tokens
from auth.bootstrap import create_app
from auth.settings import Settings

pytestmark = pytest.mark.integration


async def test_signing_up_through_the_service_saves_the_account_and_the_event(database_url: str, engine: AsyncEngine):
    with TestClient(create_app(Settings(database_url=database_url))) as client:
        created = client.post("/accounts", json={"email": "Ada@Example.com", "password": PASSWORD})
        again = client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})

    assert created.status_code == 201
    assert again.status_code == 409
    assert len(await rows(engine, accounts)) == 1
    assert len(await rows(engine, outbox)) == 1


def test_the_service_is_ready_when_its_database_answers(database_url: str):
    with TestClient(create_app(Settings(database_url=database_url))) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_service_is_not_ready_when_its_database_is_down():
    unreachable = Settings(database_url="postgresql+psycopg://auth:auth@127.0.0.1:1/auth")
    with TestClient(create_app(unreachable)) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


async def test_a_token_of_auth_is_verified_by_another_library_with_the_keys_of_the_jwks(
    database_url: str, engine: AsyncEngine
):
    with TestClient(create_app(Settings(database_url=database_url)), base_url="https://testserver") as client:
        signed_up = client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})
        token = client.post("/login", json={"email": "ada@example.com", "password": PASSWORD}).json()["access_token"]
        jwks = client.get("/.well-known/jwks.json").json()

    # PyJWT signed the token; joserfc, a different library, verifies it knowing only the published keys
    decoded = joserfc_jwt.decode(token, KeySet.import_key_set(jwks), algorithms=["ES256"])
    assert decoded.claims["sub"] == signed_up.json()["id"]
    assert decoded.claims["iss"] == "mytube-auth"
    assert decoded.header["kid"] == jwks["keys"][0]["kid"]


async def test_refreshing_and_logging_out_through_the_service(database_url: str, engine: AsyncEngine):
    with TestClient(create_app(Settings(database_url=database_url)), base_url="https://testserver") as client:
        client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})
        client.post("/login", json={"email": "ada@example.com", "password": PASSWORD})
        refresh_cookie = client.cookies["refresh_token"]
        refreshed = client.post("/refresh")
        logged_out = client.post("/logout")
        client.cookies.set("refresh_token", refresh_cookie)
        after_logout = client.post("/refresh")

    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]
    assert logged_out.status_code == 204
    assert after_logout.status_code == 401
    tokens = await rows(engine, refresh_tokens)  # the refresh replaced the token; the logout revoked the new one
    assert len(tokens) == 2
    assert all(token["revoked_at"] is not None for token in tokens)
