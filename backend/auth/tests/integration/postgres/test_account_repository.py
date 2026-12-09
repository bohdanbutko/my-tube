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


async def test_an_account_is_found_by_its_id_and_a_changed_one_is_saved(unit_of_work: Callable[[], PostgresUnitOfWork]):
    account = an_account()
    async with unit_of_work() as uow:
        await uow.accounts.add(account)
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.accounts.find_by_id(account.id)
        assert found is not None
        assert found == account
        await uow.accounts.update(found.with_password_hash("new hash").with_email(Email("ada@lovelace.test")))
        await uow.commit()

    async with unit_of_work() as uow:
        changed = await uow.accounts.find_by_id(account.id)
        assert changed is not None
        assert (changed.email, changed.password_hash) == (Email("ada@lovelace.test"), "new hash")
        assert await uow.accounts.find_by_id(uuid7()) is None


async def test_the_email_of_another_account_cannot_be_taken(unit_of_work: Callable[[], PostgresUnitOfWork]):
    ada, grace = an_account("ada@example.com"), an_account("grace@example.com")
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.accounts.add(grace)
        await uow.commit()

    async with unit_of_work() as uow:
        with pytest.raises(EmailAlreadyRegistered):
            await uow.accounts.update(ada.with_email(grace.email))


async def test_all_the_open_refresh_tokens_of_an_account_are_revoked_and_the_others_are_not(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    from datetime import timedelta

    from auth.domain.refresh_token import RefreshToken

    ada, grace = an_account("ada@example.com"), an_account("grace@example.com")
    first, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
    second, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
    third, _ = RefreshToken.issue(grace.id, NOW, timedelta(days=1))
    async with unit_of_work() as uow:
        for account in (ada, grace):
            await uow.accounts.add(account)
        for token in (first, second, third):
            await uow.refresh_tokens.add(token)
        await uow.refresh_tokens.update(first.revoke(NOW))  # one is revoked before, at its own moment
        await uow.commit()

    later = NOW + timedelta(hours=1)
    async with unit_of_work() as uow:
        await uow.refresh_tokens.revoke_all_of(ada.id, later)
        await uow.commit()

    async with unit_of_work() as uow:
        found = {token.id: await uow.refresh_tokens.find_by_hash(token.token_hash) for token in (first, second, third)}
    revoked = {token_id: token.revoked_at for token_id, token in found.items() if token is not None}
    assert len(revoked) == 3
    assert revoked[first.id] == NOW  # the first revocation stays
    assert revoked[second.id] == later
    assert revoked[third.id] is None


async def test_a_reset_token_is_taken_once_and_not_after_it_expired(unit_of_work: Callable[[], PostgresUnitOfWork]):
    from datetime import timedelta

    from auth.domain.password_reset_token import PasswordResetToken

    ada = an_account()
    fresh, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    old, _ = PasswordResetToken.issue(ada.id, NOW - timedelta(hours=1), timedelta(minutes=30))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.password_reset_tokens.add(fresh)
        await uow.password_reset_tokens.add(old)
        await uow.commit()

    async with unit_of_work() as uow:
        taken = await uow.password_reset_tokens.use(fresh.token_hash, NOW)
        assert taken is not None and (taken.id, taken.account_id, taken.used_at) == (fresh.id, ada.id, NOW)
        assert await uow.password_reset_tokens.use(old.token_hash, NOW) is None  # expired
        assert await uow.password_reset_tokens.use("no such hash", NOW) is None
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.password_reset_tokens.use(fresh.token_hash, NOW) is None  # used


async def test_of_two_requests_with_the_same_link_only_one_gets_it(unit_of_work: Callable[[], PostgresUnitOfWork]):
    import asyncio
    from datetime import timedelta

    from auth.domain.password_reset_token import PasswordResetToken

    ada = an_account()
    token, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.password_reset_tokens.add(token)
        await uow.commit()

    async def take() -> object:
        async with unit_of_work() as uow:
            taken = await uow.password_reset_tokens.use(token.token_hash, NOW)
            await uow.commit()
            return taken

    results = await asyncio.gather(take(), take(), take())

    assert sum(result is not None for result in results) == 1


async def test_a_token_that_a_refresh_replaced_remembers_by_which(unit_of_work: Callable[[], PostgresUnitOfWork]):
    from datetime import timedelta

    from auth.domain.refresh_token import RefreshToken

    ada = an_account()
    old, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
    new, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=1))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.refresh_tokens.add(old)
        await uow.refresh_tokens.add(new)
        await uow.refresh_tokens.update(old.replace_with(new.id, NOW))
        await uow.commit()

    async with unit_of_work() as uow:
        found = await uow.refresh_tokens.find_by_hash(old.token_hash)
    assert found is not None
    assert (found.revoked_at, found.replaced_by) == (NOW, new.id)


async def test_a_reset_link_is_usable_until_it_is_used_or_old_and_looking_does_not_spend_it(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    from datetime import timedelta

    from auth.domain.password_reset_token import PasswordResetToken

    ada = an_account()
    fresh, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    old, _ = PasswordResetToken.issue(ada.id, NOW - timedelta(hours=1), timedelta(minutes=30))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        await uow.password_reset_tokens.add(fresh)
        await uow.password_reset_tokens.add(old)
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.password_reset_tokens.is_usable(fresh.token_hash, NOW)
        assert await uow.password_reset_tokens.is_usable(fresh.token_hash, NOW)  # not spent by the look
        assert not await uow.password_reset_tokens.is_usable(old.token_hash, NOW)
        assert not await uow.password_reset_tokens.is_usable("no such hash", NOW)
        await uow.password_reset_tokens.use(fresh.token_hash, NOW)
        await uow.commit()

    async with unit_of_work() as uow:
        assert not await uow.password_reset_tokens.is_usable(fresh.token_hash, NOW)  # used


async def test_the_tokens_past_their_time_are_deleted_and_a_revoked_one_with_time_left_stays(
    unit_of_work: Callable[[], PostgresUnitOfWork],
):
    from datetime import timedelta

    from auth.domain.password_reset_token import PasswordResetToken
    from auth.domain.refresh_token import RefreshToken

    ada = an_account()
    old_refresh, _ = RefreshToken.issue(ada.id, NOW - timedelta(days=40), timedelta(days=30))
    alive_refresh, _ = RefreshToken.issue(ada.id, NOW, timedelta(days=30))
    old_reset, _ = PasswordResetToken.issue(ada.id, NOW - timedelta(hours=1), timedelta(minutes=30))
    alive_reset, _ = PasswordResetToken.issue(ada.id, NOW, timedelta(minutes=30))
    async with unit_of_work() as uow:
        await uow.accounts.add(ada)
        for token in (old_refresh, alive_refresh):
            await uow.refresh_tokens.add(token)
        for link in (old_reset, alive_reset):
            await uow.password_reset_tokens.add(link)
        await uow.refresh_tokens.update(alive_refresh.revoke(NOW))  # revoked, with time left: its reuse tells a theft
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.refresh_tokens.delete_expired(NOW) == 1
        assert await uow.password_reset_tokens.delete_expired(NOW) == 1
        await uow.commit()

    async with unit_of_work() as uow:
        assert await uow.refresh_tokens.find_by_hash(old_refresh.token_hash) is None
        assert await uow.refresh_tokens.find_by_hash(alive_refresh.token_hash) is not None
        assert not await uow.password_reset_tokens.is_usable(old_reset.token_hash, NOW)
        assert await uow.password_reset_tokens.is_usable(alive_reset.token_hash, NOW)
