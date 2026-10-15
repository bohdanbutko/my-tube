import pytest
from in_memory import NOW, FakePasswordHasher, InMemoryDatabase

from auth.application.errors import EmailAlreadyRegistered
from auth.application.register_account import RegisterAccount
from auth.domain.email import Email
from auth.domain.errors import InvalidEmail, InvalidPassword
from auth.domain.events import UserRegistered

PASSWORD = "correct horse battery"


async def test_the_account_is_stored_with_a_normalized_email_and_a_hashed_password(
    register_account: RegisterAccount, database: InMemoryDatabase
):
    account_id = await register_account("Ada@Example.com", PASSWORD)

    account = database.accounts[account_id]
    assert account.email == Email("ada@example.com")
    assert account.password_hash == await FakePasswordHasher().hash(PASSWORD)
    assert PASSWORD not in account.password_hash
    assert account.created_at == NOW


async def test_registration_raises_user_registered_together_with_the_account(
    register_account: RegisterAccount, database: InMemoryDatabase
):
    account_id = await register_account("ada@example.com", PASSWORD)

    assert database.events == [UserRegistered(user_id=account_id, email=Email("ada@example.com"))]


async def test_an_email_that_is_taken_is_refused_whatever_its_case_and_nothing_more_is_stored(
    register_account: RegisterAccount, database: InMemoryDatabase
):
    await register_account("ada@example.com", PASSWORD)

    with pytest.raises(EmailAlreadyRegistered):
        await register_account("ADA@example.com", PASSWORD)

    assert len(database.accounts) == 1
    assert len(database.events) == 1


@pytest.mark.parametrize(
    ("email", "password", "error"),
    [("not-an-email", PASSWORD, InvalidEmail), ("ada@example.com", "short", InvalidPassword)],
)
async def test_invalid_input_stores_nothing(
    register_account: RegisterAccount, database: InMemoryDatabase, email: str, password: str, error: type[Exception]
):
    with pytest.raises(error):
        await register_account(email, password)

    assert database.accounts == {}
    assert database.events == []
