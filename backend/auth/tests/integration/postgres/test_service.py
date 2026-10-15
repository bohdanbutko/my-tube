import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from auth.adapters.outbound.postgres.tables import accounts, outbox
from auth.bootstrap import create_app
from auth.settings import Settings

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery"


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
