from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from joserfc import jwt as joserfc_jwt
from joserfc.jwk import KeySet
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from auth.adapters.outbound.jwt_access_tokens import JwtAccessTokens
from auth.adapters.outbound.postgres.tables import accounts, outbox, refresh_tokens
from auth.bootstrap import create_app
from auth.settings import Settings

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery"


async def rows(engine: AsyncEngine, table) -> list:
    async with engine.connect() as connection:
        return list((await connection.execute(select(table))).mappings())


async def count(engine: AsyncEngine, table) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(select(func.count()).select_from(table))).scalar_one()


async def test_signing_up_through_the_service_saves_the_account_and_the_event(database_url: str, engine: AsyncEngine):
    with TestClient(create_app(Settings(database_url=database_url))) as client:
        created = client.post("/accounts", json={"email": "Ada@Example.com", "password": PASSWORD})
        again = client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})

    assert created.status_code == 201
    assert again.status_code == 409
    assert await count(engine, accounts) == 1
    assert await count(engine, outbox) == 1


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


async def test_logging_in_through_the_service_gives_a_token_that_another_service_can_verify(
    database_url: str, engine: AsyncEngine, private_key_pem: str
):
    with TestClient(create_app(Settings(database_url=database_url)), base_url="https://testserver") as client:
        signed_up = client.post("/accounts", json={"email": "ada@example.com", "password": PASSWORD})
        logged_in = client.post("/login", json={"email": "Ada@Example.com", "password": PASSWORD})
        wrong_password = client.post("/login", json={"email": "ada@example.com", "password": "wrong password here"})
        unknown_email = client.post("/login", json={"email": "nobody@example.com", "password": PASSWORD})

    assert logged_in.status_code == 200
    # another service knows only the public key (it gets it from the JWKS)
    public_key = jwt.PyJWK(JwtAccessTokens(private_key_pem, "x", timedelta(), lambda: datetime.now(UTC)).public_jwk).key
    claims = jwt.decode(logged_in.json()["access_token"], public_key, algorithms=["ES256"], issuer="mytube-auth")
    assert claims["sub"] == signed_up.json()["id"]
    assert "refresh_token" in logged_in.cookies
    assert await count(engine, refresh_tokens) == 1
    assert (wrong_password.status_code, wrong_password.json()) == (unknown_email.status_code, unknown_email.json())
    assert wrong_password.status_code == 401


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
    (token,) = await rows(engine, refresh_tokens)
    assert token["revoked_at"] is not None
