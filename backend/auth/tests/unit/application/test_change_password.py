import pytest
from in_memory import (
    NOW,
    PASSWORD,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)

from auth.application.change_password import ChangePassword
from auth.application.errors import InvalidCredentials
from auth.application.login import Login
from auth.application.register_account import RegisterAccount
from auth.domain.errors import InvalidPassword

NEW_PASSWORD = "a brand new password"


@pytest.fixture
def change_password(database: InMemoryDatabase, hasher: FakePasswordHasher) -> ChangePassword:
    return ChangePassword(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)


@pytest.fixture
async def ada(register_account: RegisterAccount):
    return await register_account("ada@example.com", PASSWORD)


async def test_after_a_change_only_the_new_password_logs_in(change_password: ChangePassword, login: Login, ada):
    await change_password(ada, PASSWORD, NEW_PASSWORD)

    assert (await login("ada@example.com", NEW_PASSWORD)).access_token.value.endswith(str(ada))
    with pytest.raises(InvalidCredentials):
        await login("ada@example.com", PASSWORD)


async def test_all_the_refresh_tokens_of_the_account_are_revoked_and_those_of_others_are_not(
    change_password: ChangePassword,
    register_account: RegisterAccount,
    login: Login,
    database: InMemoryDatabase,
    ada,
):
    grace = await register_account("grace@example.com", PASSWORD)
    await login("ada@example.com", PASSWORD)  # two sessions of Ada, one of Grace
    await login("ada@example.com", PASSWORD)
    await login("grace@example.com", PASSWORD)

    await change_password(ada, PASSWORD, NEW_PASSWORD)

    revoked = {token.account_id: token.revoked_at for token in database.refresh_tokens.values()}
    assert [t.revoked_at for t in database.refresh_tokens.values() if t.account_id == ada] == [NOW, NOW]
    assert revoked[grace] is None


async def test_a_wrong_current_password_changes_nothing(
    change_password: ChangePassword, login: Login, database: InMemoryDatabase, ada
):
    await login("ada@example.com", PASSWORD)

    with pytest.raises(InvalidCredentials):
        await change_password(ada, "not the password", NEW_PASSWORD)

    assert (await login("ada@example.com", PASSWORD)).refresh_token  # still the old password, and not logged out
    assert all(token.revoked_at is None for token in database.refresh_tokens.values())


async def test_a_new_password_that_is_not_valid_is_refused_and_changes_nothing(
    change_password: ChangePassword, login: Login, ada
):
    with pytest.raises(InvalidPassword):
        await change_password(ada, PASSWORD, "short")

    assert await login("ada@example.com", PASSWORD)


async def test_an_account_that_does_not_exist_is_a_wrong_password_too(change_password: ChangePassword):
    from uuid import uuid7

    with pytest.raises(InvalidCredentials):
        await change_password(uuid7(), PASSWORD, NEW_PASSWORD)
