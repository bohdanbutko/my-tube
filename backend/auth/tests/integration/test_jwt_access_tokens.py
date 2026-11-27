import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import jwt
import pytest

from auth.adapters.outbound.jwt_access_tokens import JwtAccessTokens
from auth.application.errors import InvalidAccessToken

NOW = datetime(2026, 10, 20, 12, 0, 0, tzinfo=UTC)
LIFETIME = timedelta(minutes=15)


def test_a_service_that_has_only_the_public_key_can_verify_the_token_and_read_its_claims(private_key_pem: str):
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: NOW)
    account_id = uuid7()

    access_token = tokens.issue(account_id)

    # what another service does: it knows the public key (from the JWKS) and nothing else
    public_key = jwt.PyJWK(tokens.public_jwk).key
    claims = jwt.decode(
        access_token.value,
        public_key,
        algorithms=["ES256"],
        issuer="mytube-auth",
        audience="mytube",
        leeway=0,
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims == {
        "sub": str(account_id),
        "iss": "mytube-auth",
        "aud": "mytube",
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + LIFETIME).timestamp()),
    }
    assert access_token.expires_in == 900
    header = jwt.get_unverified_header(access_token.value)
    assert header == {"alg": "ES256", "typ": "JWT", "kid": tokens.public_jwk["kid"]}


def test_the_key_id_is_the_thumbprint_of_the_public_key(private_key_pem: str):
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: NOW)
    jwk = tokens.public_jwk

    # RFC 7638: the SHA-256 of the required members in alphabetical order, without spaces
    canonical = json.dumps({member: jwk[member] for member in ("crv", "kty", "x", "y")}, separators=(",", ":"))
    thumbprint = base64.urlsafe_b64encode(hashlib.sha256(canonical.encode()).digest()).rstrip(b"=").decode()
    assert jwk["kid"] == thumbprint
    assert (jwk["kty"], jwk["crv"], jwk["alg"], jwk["use"]) == ("EC", "P-256", "ES256", "sig")
    assert "d" not in jwk  # the private part never leaves


def test_a_token_of_ours_gives_its_account_back(private_key_pem: str):
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: datetime.now(UTC))
    account_id = uuid7()

    assert tokens.verify(tokens.issue(account_id).value) == account_id


def test_a_token_that_is_expired_forged_foreign_or_not_a_token_is_invalid(private_key_pem: str):
    now = datetime.now(UTC)
    ours = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: now)
    expired = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: now - timedelta(days=1))
    other_issuer = JwtAccessTokens(private_key_pem, "somebody-else", "mytube", LIFETIME, lambda: now)
    other_audience = JwtAccessTokens(private_key_pem, "mytube-auth", "another-application", LIFETIME, lambda: now)
    forged = jwt.encode(
        {"sub": str(uuid7()), "iss": "mytube-auth", "exp": 4102444800},
        "a-secret-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )

    for value in (
        expired.issue(uuid7()).value,
        other_issuer.issue(uuid7()).value,
        other_audience.issue(uuid7()).value,
        forged,
        "garbage",
        "",
    ):
        with pytest.raises(InvalidAccessToken):
            ours.verify(value)


def test_a_service_token_names_the_service_and_its_scopes_and_is_not_a_users_token(private_key_pem: str):
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: datetime.now(UTC))

    value = tokens.issue_service("notification", frozenset({"email:read"})).value

    service = tokens.verify_service(value)
    assert (service.client_id, service.scopes) == ("notification", {"email:read"})
    claims = jwt.decode(value, options={"verify_signature": False})
    assert claims["sub"] == "service:notification"
    with pytest.raises(InvalidAccessToken):
        tokens.verify(value)  # the other services take it for an invalid token too: its `sub` is not an account id


def test_a_users_token_is_not_a_service_token(private_key_pem: str):
    tokens = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: datetime.now(UTC))

    with pytest.raises(InvalidAccessToken):
        tokens.verify_service(tokens.issue(uuid7()).value)


def test_an_expired_or_foreign_service_token_is_invalid(private_key_pem: str):
    now = datetime.now(UTC)
    ours = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: now)
    expired = JwtAccessTokens(private_key_pem, "mytube-auth", "mytube", LIFETIME, lambda: now - timedelta(days=1))
    other_audience = JwtAccessTokens(private_key_pem, "mytube-auth", "another-application", LIFETIME, lambda: now)

    for value in (expired.issue_service("n", frozenset()).value, other_audience.issue_service("n", frozenset()).value):
        with pytest.raises(InvalidAccessToken):
            ours.verify_service(value)
