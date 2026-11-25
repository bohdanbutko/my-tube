from uuid import uuid7

import pytest
from in_memory import PASSWORD, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.change_email import ChangeEmail
from auth.application.errors import EmailAlreadyRegistered, InvalidCredentials
from auth.application.login import Login
from auth.application.register_account import RegisterAccount
from auth.domain.email import Email
from auth.domain.errors import InvalidEmail
from auth.domain.events import UserEmailChanged, UserRegistered


@pytest.fixture
def change_email(database: InMemoryDatabase, hasher: FakePasswordHasher) -> ChangeEmail:
    return ChangeEmail(lambda: InMemoryUnitOfWork(database), hasher)


@pytest.fixture
async def ada(register_account: RegisterAccount):
    return await register_account("ada@example.com", PASSWORD)


async def test_after_a_change_the_new_email_logs_in_and_the_old_one_does_not_and_the_event_is_saved(
    change_email: ChangeEmail, login: Login, database: InMemoryDatabase, ada
):
    await change_email(ada, PASSWORD, "Ada.Lovelace@Example.com")

    assert await login("ada.lovelace@example.com", PASSWORD)  # an email is kept in lower case
    with pytest.raises(InvalidCredentials):
        await login("ada@example.com", PASSWORD)
    assert database.events == [
        UserRegistered(ada, Email("ada@example.com")),
        UserEmailChanged(ada, Email("ada.lovelace@example.com")),
    ]


async def test_a_wrong_password_changes_nothing_and_tells_nobody(
    change_email: ChangeEmail, login: Login, database: InMemoryDatabase, ada
):
    with pytest.raises(InvalidCredentials):
        await change_email(ada, "not the password", "other@example.com")

    assert await login("ada@example.com", PASSWORD)
    assert len(database.events) == 1  # only the registration


async def test_an_email_of_another_account_is_refused_and_changes_nothing(
    change_email: ChangeEmail, register_account: RegisterAccount, login: Login, database: InMemoryDatabase, ada
):
    await register_account("grace@example.com", PASSWORD)

    with pytest.raises(EmailAlreadyRegistered):
        await change_email(ada, PASSWORD, "GRACE@example.com")

    assert await login("ada@example.com", PASSWORD)
    assert len(database.events) == 2  # the two registrations


async def test_the_same_email_again_changes_nothing_and_tells_nobody(
    change_email: ChangeEmail, database: InMemoryDatabase, ada
):
    await change_email(ada, PASSWORD, "ADA@example.com")

    assert len(database.events) == 1


async def test_an_email_that_cannot_be_one_is_refused(change_email: ChangeEmail, ada):
    with pytest.raises(InvalidEmail):
        await change_email(ada, PASSWORD, "not-an-email")


async def test_an_account_that_does_not_exist_is_a_wrong_password_too(change_email: ChangeEmail):
    with pytest.raises(InvalidCredentials):
        await change_email(uuid7(), PASSWORD, "new@example.com")
