import base64
import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from auth.application.errors import InvalidAccessToken
from auth.application.ports import AccessToken

ALGORITHM = "ES256"


class JwtAccessTokens:
    """Access tokens signed with ES256 (0034). The public key, with its `kid`, is what the JWKS publishes."""

    def __init__(
        self, private_key_pem: str, issuer: str, audience: str, lifetime: timedelta, now: Callable[[], datetime]
    ):
        private_key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)
        if not isinstance(private_key, ec.EllipticCurvePrivateKey):
            raise TypeError("the signing key must be an elliptic curve (P-256) key")
        self._private_key = private_key
        self._issuer = issuer
        self._audience = audience
        self._lifetime = lifetime
        self._now = now
        self._public_key = private_key.public_key()
        jwk: dict[str, Any] = ECAlgorithm.to_jwk(self._public_key, as_dict=True)
        # RFC 7638: the key id is the SHA-256 of the required members in alphabetical order, without spaces
        canonical = json.dumps({member: jwk[member] for member in ("crv", "kty", "x", "y")}, separators=(",", ":"))
        kid = base64.urlsafe_b64encode(hashlib.sha256(canonical.encode()).digest()).rstrip(b"=").decode()
        self.public_jwk: dict[str, Any] = {**jwk, "kid": kid, "alg": ALGORITHM, "use": "sig"}

    def issue(self, account_id: UUID) -> AccessToken:
        issued_at = self._now()
        claims = {
            "sub": str(account_id),
            "iss": self._issuer,
            "aud": self._audience,
            "iat": int(issued_at.timestamp()),
            "exp": int((issued_at + self._lifetime).timestamp()),
        }
        token = jwt.encode(claims, self._private_key, algorithm=ALGORITHM, headers={"kid": self.public_jwk["kid"]})
        return AccessToken(value=token, expires_in=int(self._lifetime.total_seconds()))

    def verify(self, value: str) -> UUID:
        """The account of an access token this service issued. The algorithm is fixed here and never read from the
        token; `exp`, `iss`, `aud`, and `sub` are required."""
        try:
            claims = jwt.decode(
                value,
                self._public_key,
                algorithms=[ALGORITHM],
                issuer=self._issuer,
                audience=self._audience,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
            return UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidAccessToken from error
