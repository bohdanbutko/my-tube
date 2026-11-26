from dataclasses import dataclass
from uuid import UUID

import jwt
from jwt.algorithms import ECAlgorithm

from mytube_common.auth.jwks import JwksClient, UnknownKey

ALGORITHM = "ES256"  # fixed here, never read from the token: the header of a token is chosen by whoever made it
LEEWAY_SECONDS = 10  # for the clocks of two machines that do not agree to the second


class InvalidToken(Exception):
    """The token is not an access token issued by auth that is still valid. A service answers 401."""


@dataclass(frozen=True)
class Principal:
    """Who the token belongs to."""

    account_id: UUID


class JwtVerifier:
    """Checks an access token of auth (0034) with the cached public keys, without calling auth for every token."""

    def __init__(self, jwks: JwksClient, issuer: str, audience: str):
        self._jwks = jwks
        self._issuer = issuer
        self._audience = audience

    async def verify(self, token: str) -> Principal:
        """Raises `InvalidToken` for a bad token and `JwksUnavailable` when the keys cannot be had at all."""
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if not isinstance(kid, str):
                raise InvalidToken("the token has no key id")
            public_key = ECAlgorithm.from_jwk(await self._jwks.key_for(kid))
            claims = jwt.decode(
                token,
                public_key,  # ty: ignore[invalid-argument-type]
                algorithms=[ALGORITHM],
                issuer=self._issuer,
                audience=self._audience,  # a token meant for another application is not ours (E14-S1)
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
            return Principal(account_id=UUID(claims["sub"]))
        except UnknownKey as error:
            raise InvalidToken("the token is signed with a key auth does not publish") from error
        except (jwt.PyJWTError, ValueError, TypeError) as error:
            raise InvalidToken(str(error)) from error


def bearer_token(authorization: str | None) -> str:
    """The token of an `Authorization: Bearer <token>` header (the scheme name is case-insensitive, RFC 9110)."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise InvalidToken("the request has no bearer token")
    return token.strip()
