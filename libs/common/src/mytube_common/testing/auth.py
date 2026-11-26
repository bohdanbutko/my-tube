"""A fake `auth` for the tests of the services that verify access tokens: signing keys, tokens, and a JWKS endpoint."""

import asyncio
import time
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from mytube_common.auth import JwksClient, JwtVerifier

ISSUER = "mytube-auth"
AUDIENCE = "mytube"
JWKS_URL = "http://auth.test/.well-known/jwks.json"


class SigningKey:
    def __init__(self, kid: str | None = None):
        self.kid = kid or uuid4().hex
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.jwk: dict[str, Any] = {
            **ECAlgorithm.to_jwk(self.private.public_key(), as_dict=True),
            "kid": self.kid,
            "alg": "ES256",
            "use": "sig",
        }

    def token(self, account_id: UUID | None = None, **changes: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": str(account_id or uuid4()),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 900,
        } | changes
        claims = {name: value for name, value in claims.items() if value is not None}
        return jwt.encode(claims, self.private, algorithm="ES256", headers={"kid": self.kid})


class FakeAuth:
    """Serves the JWKS of `keys`; `requests` counts the calls and `down` makes it refuse them."""

    def __init__(self, *keys: SigningKey):
        self.keys = list(keys)
        self.requests = 0
        self.down = False

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        await asyncio.sleep(0)  # a real request lets other tasks run; without this the tasks would never overlap
        if self.down:
            return httpx.Response(503)
        return httpx.Response(200, json={"keys": [key.jwk for key in self.keys]})

    def http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))


class Clock:
    """A clock the test moves by hand, so the tests of the cache do not sleep."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def jwks_http(*keys: SigningKey, down: bool = False) -> httpx.AsyncClient:
    """An HTTP client with a fake auth behind it, serving the keys; `down` makes that auth refuse every request."""
    auth = FakeAuth(*keys)
    auth.down = down
    return auth.http()


def verifier_with(*keys: SigningKey, down: bool = False) -> JwtVerifier:
    return JwtVerifier(JwksClient(JWKS_URL, jwks_http(*keys, down=down)), issuer=ISSUER, audience=AUDIENCE)
