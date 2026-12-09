import httpx
import pytest
from fastapi import FastAPI, Request
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from auth.adapters.inbound.http.limits import address_of

PROXY = "10.0.0.1"
FORWARDED = {"X-Forwarded-For": "203.0.113.7"}


async def address_seen(*, peer: str, trusted: str, headers: dict[str, str]) -> str:
    """What the limits see as the address, with the proxy headers handled as uvicorn does when it is told which proxies
    to trust (`FORWARDED_ALLOW_IPS`)."""
    app = FastAPI()
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted)

    @app.get("/")
    async def address(request: Request) -> str:
        return address_of(request)

    transport = httpx.ASGITransport(app=app, client=(peer, 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return (await client.get("/", headers=headers)).json()


@pytest.mark.parametrize(
    ("peer", "trusted", "headers", "expected"),
    [
        (PROXY, PROXY, FORWARDED, "203.0.113.7"),
        (PROXY, "127.0.0.1", FORWARDED, PROXY),
        ("198.51.100.9", PROXY, FORWARDED, "198.51.100.9"),
        (PROXY, PROXY, {}, PROXY),
    ],
    ids=["behind-a-trusted-proxy", "proxy-not-trusted", "client-lies-to-the-service", "no-header"],
)
async def test_the_limits_see_the_address_the_trusted_proxy_forwards_and_never_one_a_client_makes_up(
    peer: str, trusted: str, headers: dict[str, str], expected: str
):
    assert await address_seen(peer=peer, trusted=trusted, headers=headers) == expected
