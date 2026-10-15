from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid7

import pytest

from auth.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from auth.application.errors import EmailAlreadyRegistered
from auth.domain.account import Account
from auth.domain.email import Email

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 16, 12, 0, 0, 123456, tzinfo=UTC)


def an_account(email: str = "ada@example.com") -> Account:
    return Account(id=uuid7(), email=Email(email), password_hash="hash", created_at=NOW)


async def test_an_added_account_is_found_by_its_email(unit_of_work: Callable[[], PostgresUnitOfWork]):
    account = an_account()
    async with unit_of_work() as uow:
        await uow.accounts.add(account)
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.accounts.find_by_email(Email("ADA@example.com")) == account
        assert await uow.accounts.find_by_email(Email("grace@example.com")) is None


async def test_a_second_account_with_the_same_email_is_refused(unit_of_work: Callable[[], PostgresUnitOfWork]):
    async with unit_of_work() as uow:
        await uow.accounts.add(an_account())
        await uow.commit()

    async with unit_of_work() as uow:
        with pytest.raises(EmailAlreadyRegistered):
            await uow.accounts.add(an_account())
