"""A fake `auth` for the tests: a signing key, access tokens, and the JWKS client that serves its public key."""

import time
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm
from mytube_common.auth import JwksClient, JwtVerifier

ISSUER = "mytube-auth"
JWKS_URL = "http://auth.test/.well-known/jwks.json"


class SigningKey:
    def __init__(self) -> None:
        self.kid = uuid4().hex
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.jwk: dict[str, Any] = {
            **ECAlgorithm.to_jwk(self.private.public_key(), as_dict=True),
            "kid": self.kid,
            "alg": "ES256",
            "use": "sig",
        }

    def token(self, account_id: UUID, **changes: Any) -> str:
        now = int(time.time())
        claims = {"sub": str(account_id), "iss": ISSUER, "iat": now, "exp": now + 900} | changes
        return jwt.encode(claims, self.private, algorithm="ES256", headers={"kid": self.kid})


def jwks_http(*keys: SigningKey, down: bool = False) -> httpx.AsyncClient:
    """An HTTP client with a fake auth behind it, serving the keys; `down` makes that auth refuse every request."""

    def handle(_request: httpx.Request) -> httpx.Response:
        if down:
            return httpx.Response(503)
        return httpx.Response(200, json={"keys": [key.jwk for key in keys]})

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def verifier_with(*keys: SigningKey, down: bool = False) -> JwtVerifier:
    return JwtVerifier(JwksClient(JWKS_URL, jwks_http(*keys, down=down)), issuer=ISSUER)
