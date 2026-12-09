import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from auth.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import RefreshToken

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def an_account() -> Account:
    return Account(id=uuid7(), email=Email("ada@example.com"), password_hash="hash", created_at=NOW)


async def test_every_link_of_an_account_that_is_not_used_is_ended_and_the_links_of_others_are_not(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    ada, grace = an_account(), Account(uuid7(), Email("grace@example.com"), "hash", NOW)
    first, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    second, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    hers, _ = PasswordResetToken.issue(grace.id, NOW, timedelta(minutes=30))
    async with unit_of_work() as uow:
        for account in (ada, grace):
            await uow.accounts.add(account)
        for token in (first, second, hers):
            await uow.password_reset_tokens.add(token)
        await uow.commit()

    async with unit_of_work() as uow:
        await uow.password_reset_tokens.end_all_of(ada.id, NOW)
        await uow.commit()

    async with unit_of_work() as uow:
        usable = {
            name: await uow.password_reset_tokens.is_usable(token.token_hash, NOW)
            for name, token in (("first", first), ("second", second), ("hers", hers))
        }
    assert usable == {"first": False, "second": False, "hers": True}


async def test_a_refresh_token_that_is_looked_at_is_held_until_the_transaction_ends(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    """Two tabs that refresh at the same moment must not both take the same token for a fresh one: the second waits,
    finds it replaced, and is told it came a moment after the first."""
    ada = an_account()
    token, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.refresh_tokens.add(token)
        await uow.commit()

    async def looks_to_replace() -> RefreshToken | None:
        async with unit_of_work() as second:
            return await second.refresh_tokens.find_by_hash(token.token_hash)

    async with unit_of_work() as first:
        await first.refresh_tokens.find_by_hash(token.token_hash)
        waiting = asyncio.create_task(looks_to_replace())
        done, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not done
        replacement, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
        await first.refresh_tokens.add(replacement)
        await first.refresh_tokens.update(token.replace_with(replacement.id, NOW))
        await first.commit()

    seen = await asyncio.wait_for(waiting, timeout=5)
    assert seen is not None and seen.replaced_by == replacement.id  # it sees what the first one did
