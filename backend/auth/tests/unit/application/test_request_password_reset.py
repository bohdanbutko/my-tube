from datetime import timedelta

import pytest
from in_memory import NOW, PASSWORD, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset
from auth.domain.email import Email
from auth.domain.events import PasswordResetRequested, UserRegistered
from auth.domain.refresh_token import hash_secret

LINK = "http://localhost:5173/reset-password"
LIFETIME = timedelta(minutes=30)


@pytest.fixture
def request_reset(database: InMemoryDatabase) -> RequestPasswordReset:
    return RequestPasswordReset(lambda: InMemoryUnitOfWork(database), lambda: NOW, LIFETIME, LINK)


@pytest.fixture
async def ada(register_account: RegisterAccount):
    return await register_account("ada@example.com", PASSWORD)


async def test_a_known_email_gets_a_token_that_is_kept_hashed_and_a_link_goes_out_in_the_event(
    request_reset: RequestPasswordReset, database: InMemoryDatabase, ada
):
    await request_reset("Ada@Example.com")

    (token,) = database.password_reset_tokens.values()
    assert (token.account_id, token.expires_at, token.used_at) == (ada, NOW + LIFETIME, None)
    requested = [event for event in database.events if isinstance(event, PasswordResetRequested)]
    (event,) = requested
    assert (event.user_id, event.email) == (ada, Email("ada@example.com"))
    secret = event.reset_link.removeprefix(f"{LINK}?token=")
    assert hash_secret(secret) == token.token_hash
    assert secret not in token.token_hash


@pytest.mark.parametrize("email", ["nobody@example.com", "not-an-email", ""])
async def test_an_unknown_email_or_one_that_cannot_exist_is_answered_the_same_and_leaves_nothing(
    request_reset: RequestPasswordReset, database: InMemoryDatabase, ada, email: str
):
    await request_reset(email)  # no error: the answer must not tell the known emails from the unknown ones

    assert database.password_reset_tokens == {}
    assert database.events == [UserRegistered(ada, Email("ada@example.com"))]
