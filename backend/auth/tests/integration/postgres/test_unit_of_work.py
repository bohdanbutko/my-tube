from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from auth.adapters.outbound.argon2_hasher import Argon2PasswordHasher
from auth.adapters.outbound.jwt_access_tokens import JwtAccessTokens
from auth.adapters.outbound.postgres.tables import accounts, outbox, refresh_tokens
from auth.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from auth.application.login import Login
from auth.application.register_account import RegisterAccount
from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.events import UserRegistered
from auth.domain.refresh_token import hash_secret

pytestmark = pytest.mark.integration


async def rows(engine: AsyncEngine, table) -> list:
    async with engine.connect() as connection:
        return list((await connection.execute(select(table))).mappings())


async def test_registration_saves_the_account_and_the_event_in_one_commit(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    register_account = RegisterAccount(unit_of_work, Argon2PasswordHasher(), lambda: datetime.now(UTC))

    account_id = await register_account("Ada@Example.com", "correct horse battery")

    (account,) = await rows(engine, accounts)
    assert (account["id"], account["email"]) == (account_id, "ada@example.com")
    assert account["password_hash"].startswith("$argon2id$")
    (event,) = await rows(engine, outbox)
    assert (event["topic"], event["type"], event["source"], event["key"]) == (
        "identity-events",
        "mytube.auth.UserRegistered",
        "auth",
        str(account_id),
    )
    assert event["payload"] == {"user_id": str(account_id), "email": "ada@example.com"}
    assert event["published_at"] is None


async def test_leaving_without_a_commit_saves_neither_the_account_nor_the_event(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork]
):
    account = Account(uuid7(), Email("ada@example.com"), "hash", datetime.now(UTC))

    async with unit_of_work() as uow:
        await uow.accounts.add(account)
        uow.events.add(UserRegistered(user_id=account.id, email=account.email))

    assert await rows(engine, accounts) == []
    assert await rows(engine, outbox) == []


async def test_a_login_saves_the_hash_of_the_refresh_token(
    engine: AsyncEngine, unit_of_work: Callable[[], PostgresUnitOfWork], private_key_pem: str
):
    hasher = Argon2PasswordHasher()
    now = lambda: datetime.now(UTC)  # noqa: E731
    account_id = await RegisterAccount(unit_of_work, hasher, now)("ada@example.com", "correct horse battery")
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", timedelta(minutes=15), now)

    login = Login(unit_of_work, hasher, tokens, now, timedelta(days=30))
    result = await login("ada@example.com", "correct horse battery")

    (token,) = await rows(engine, refresh_tokens)
    assert token["account_id"] == account_id
    assert token["token_hash"] == hash_secret(result.refresh_token)
    assert result.refresh_token not in token["token_hash"]
    assert token["revoked_at"] is None
    assert token["expires_at"] - token["created_at"] == timedelta(days=30)
