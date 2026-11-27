from uuid import uuid4

import pytest
from in_memory import PASSWORD, FakeAccessTokens, FakeServiceClients, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.errors import AccountNotFound, InvalidAccessToken, InvalidServiceCredentials
from auth.application.register_account import RegisterAccount
from auth.application.service_tokens import EMAIL_READ, IssueServiceToken, LookUpEmail


@pytest.fixture
def tokens() -> FakeAccessTokens:
    return FakeAccessTokens()


@pytest.fixture
def issue_service_token(tokens: FakeAccessTokens) -> IssueServiceToken:
    return IssueServiceToken(FakeServiceClients({"notification": "its-secret"}), tokens)


@pytest.fixture
def look_up_email(database: InMemoryDatabase, tokens: FakeAccessTokens) -> LookUpEmail:
    return LookUpEmail(lambda: InMemoryUnitOfWork(database), tokens)


def test_a_service_with_the_right_secret_gets_a_token_that_can_read_emails(
    issue_service_token: IssueServiceToken, tokens: FakeAccessTokens
):
    token = issue_service_token("notification", "its-secret")

    service = tokens.verify_service(token.value)
    assert (service.client_id, service.scopes) == ("notification", {EMAIL_READ})


@pytest.mark.parametrize(
    ("client_id", "secret"), [("notification", "wrong"), ("somebody", "its-secret"), ("notification", "")]
)
def test_a_wrong_secret_or_an_unknown_service_gets_no_token(
    issue_service_token: IssueServiceToken, client_id: str, secret: str
):
    with pytest.raises(InvalidServiceCredentials):
        issue_service_token(client_id, secret)


async def test_a_service_token_gives_the_email_of_an_account(
    issue_service_token: IssueServiceToken, look_up_email: LookUpEmail, register_account: RegisterAccount
):
    account_id = await register_account("Ada@Example.com", PASSWORD)

    email = await look_up_email(issue_service_token("notification", "its-secret").value, account_id)

    assert email == "ada@example.com"


async def test_an_account_that_does_not_exist_has_no_email(
    issue_service_token: IssueServiceToken, look_up_email: LookUpEmail
):
    with pytest.raises(AccountNotFound):
        await look_up_email(issue_service_token("notification", "its-secret").value, uuid4())


async def test_nothing_but_a_service_token_with_the_scope_reads_an_email(
    look_up_email: LookUpEmail, tokens: FakeAccessTokens, register_account: RegisterAccount
):
    account_id = await register_account("ada@example.com", PASSWORD)
    without_scope = tokens.issue_service("notification", frozenset()).value
    users_token = tokens.issue(account_id).value

    for value in (without_scope, users_token, "garbage"):
        with pytest.raises(InvalidAccessToken):
            await look_up_email(value, account_id)
