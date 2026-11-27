import json
from uuid import UUID, uuid4

import httpx
import pytest

from mytube_common.auth import AuthClient, AuthUnavailable
from mytube_common.testing.auth import Clock

BASE = "http://auth.test"
USER = uuid4()


class FakeServiceAuth:
    """What `auth` does for a service (0045): a token for the right secret, an email for a token it issued."""

    def __init__(self) -> None:
        self.tokens_issued = 0
        self.email_requests = 0
        self.fail_with: int | None = None
        self.emails: dict[UUID, str] = {USER: "ada@example.com"}
        self.valid_token = ""

    async def handle(self, request: httpx.Request) -> httpx.Response:
        if self.fail_with:
            return httpx.Response(self.fail_with)
        if request.url.path == "/service-token":
            body = json.loads(request.content)
            if body != {"client_id": "notification", "client_secret": "its-secret"}:
                return httpx.Response(401)
            self.tokens_issued += 1
            self.valid_token = f"token-{self.tokens_issued}"
            return httpx.Response(200, json={"access_token": self.valid_token, "expires_in": 900})
        self.email_requests += 1
        if request.headers.get("authorization") != f"Bearer {self.valid_token}":
            return httpx.Response(401)
        email = self.emails.get(UUID(request.url.path.split("/")[2]))
        return httpx.Response(200, json={"email": email}) if email else httpx.Response(404)


@pytest.fixture
def auth() -> FakeServiceAuth:
    return FakeServiceAuth()


@pytest.fixture
def clock() -> Clock:
    return Clock()


def client_for(auth: FakeServiceAuth, clock: Clock, secret: str = "its-secret") -> AuthClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(auth.handle))
    return AuthClient(BASE, http, "notification", secret, clock=clock)


async def test_the_email_of_a_user_comes_from_auth(auth: FakeServiceAuth, clock: Clock):
    assert await client_for(auth, clock).email_of(USER) == "ada@example.com"


async def test_an_account_that_does_not_exist_has_no_email(auth: FakeServiceAuth, clock: Clock):
    assert await client_for(auth, clock).email_of(uuid4()) is None


async def test_one_token_serves_many_requests_until_it_is_about_to_expire(auth: FakeServiceAuth, clock: Clock):
    client = client_for(auth, clock)

    await client.email_of(USER)
    await client.email_of(USER)
    assert auth.tokens_issued == 1

    clock.advance(900)
    await client.email_of(USER)
    assert auth.tokens_issued == 2


async def test_a_token_that_auth_no_longer_accepts_is_replaced_once(auth: FakeServiceAuth, clock: Clock):
    client = client_for(auth, clock)
    await client.email_of(USER)
    auth.valid_token = "revoked-elsewhere"

    assert await client.email_of(USER) == "ada@example.com"
    assert auth.tokens_issued == 2


@pytest.mark.parametrize("status", [500, 503])
async def test_an_auth_that_fails_is_unavailable_so_the_event_is_retried(
    auth: FakeServiceAuth, clock: Clock, status: int
):
    auth.fail_with = status

    with pytest.raises(AuthUnavailable):
        await client_for(auth, clock).email_of(USER)


async def test_a_wrong_secret_is_unavailable_too_because_waiting_does_not_fix_it_but_a_deploy_does(
    auth: FakeServiceAuth, clock: Clock
):
    with pytest.raises(AuthUnavailable):
        await client_for(auth, clock, secret="wrong").email_of(USER)


async def test_an_auth_that_cannot_be_reached_is_unavailable():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(refuse))

    with pytest.raises(AuthUnavailable):
        await AuthClient(BASE, http, "notification", "its-secret").email_of(USER)
