import pytest
from in_memory import (
    NOW,
    PASSWORD,
    REFRESH_LIFETIME,
    FakeAccessTokens,
    FakePasswordHasher,
    InMemoryDatabase,
    InMemoryUnitOfWork,
)

from auth.application.errors import InvalidCredentials
from auth.application.login import Login
from auth.application.register_account import RegisterAccount
from auth.domain.secret import hash_secret


@pytest.fixture(autouse=True)
async def ada(register_account: RegisterAccount, hasher: FakePasswordHasher):
    account_id = await register_account("ada@example.com", PASSWORD)
    hasher.verifications = 0  # only the logins are counted
    return account_id


async def test_right_credentials_give_an_access_token_and_a_refresh_token_that_is_kept_hashed(
    login: Login, database: InMemoryDatabase, ada
):
    result = await login("ADA@example.com", PASSWORD)

    assert result.access_token.value == f"access-token-of-{ada}"
    assert result.access_token.expires_in > 0
    (stored,) = database.refresh_tokens.values()
    assert stored.token_hash == hash_secret(result.refresh_token)
    assert result.refresh_token not in stored.token_hash
    assert (stored.account_id, stored.expires_at) == (ada, NOW + REFRESH_LIFETIME)


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("ada@example.com", "wrong password here"),
        ("nobody@example.com", PASSWORD),
    ],
)
async def test_a_wrong_password_and_an_unknown_email_fail_the_same_way_and_cost_the_same_work(
    login: Login, database: InMemoryDatabase, hasher: FakePasswordHasher, email: str, password: str
):
    with pytest.raises(InvalidCredentials):
        await login(email, password)

    assert hasher.verifications == 1  # an unknown email is verified against a dummy hash, so it takes as long
    assert database.refresh_tokens == {}


@pytest.mark.parametrize(("email", "password"), [("not-an-email", PASSWORD), ("ada@example.com", "short")])
async def test_input_that_cannot_be_valid_is_just_invalid_credentials(
    login: Login, hasher: FakePasswordHasher, email: str, password: str
):
    with pytest.raises(InvalidCredentials):
        await login(email, password)

    assert hasher.verifications == 0  # it never reaches the expensive check


async def test_no_connection_is_held_while_the_password_is_checked(database: InMemoryDatabase):
    held_during_the_check: list[int] = []

    class WatchingHasher(FakePasswordHasher):
        async def verify(self, password_hash: str, password: str) -> bool:
            held_during_the_check.append(database.open_units_of_work)
            return await super().verify(password_hash, password)

    hasher = WatchingHasher()
    await RegisterAccount(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)("grace@example.com", PASSWORD)
    held_during_the_check.clear()
    login = Login(lambda: InMemoryUnitOfWork(database), hasher, FakeAccessTokens(), lambda: NOW, REFRESH_LIFETIME)

    await login("grace@example.com", PASSWORD)

    assert held_during_the_check == [0]
