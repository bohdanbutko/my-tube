import base64
import hashlib
import hmac
import json
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization

from mytube_common.auth import InvalidToken, JwksClient, JwtVerifier, Principal, bearer_token
from mytube_common.testing.auth import AUDIENCE, ISSUER, JWKS_URL, FakeAuth, SigningKey


def verifier_for(auth: FakeAuth) -> JwtVerifier:
    return JwtVerifier(JwksClient(JWKS_URL, auth.http()), issuer=ISSUER, audience=AUDIENCE)


async def test_a_valid_token_gives_the_account_it_belongs_to():
    key, account_id = SigningKey(), uuid4()
    verifier = verifier_for(FakeAuth(key))

    assert await verifier.verify(key.token(account_id)) == Principal(account_id=account_id)


async def test_many_tokens_are_verified_without_asking_auth_each_time():
    key = SigningKey()
    auth = FakeAuth(key)
    verifier = verifier_for(auth)

    for _ in range(100):
        await verifier.verify(key.token())

    assert auth.requests == 1


async def test_a_token_signed_after_a_key_rotation_is_accepted():
    old, new = SigningKey(), SigningKey()
    auth = FakeAuth(old, new)  # auth publishes the new key next to the old one before it signs with it
    verifier = verifier_for(auth)

    assert await verifier.verify(new.token())
    assert await verifier.verify(old.token())


async def test_a_token_that_expired_a_moment_ago_is_still_accepted_for_the_sake_of_the_clocks():
    key = SigningKey()
    verifier = verifier_for(FakeAuth(key))
    now = int(time.time())

    assert await verifier.verify(key.token(exp=now - 5))
    with pytest.raises(InvalidToken):
        await verifier.verify(key.token(exp=now - 60))


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": 1},  # expired long ago
        {"iss": "somebody-else"},
        {"aud": "another-application"},  # a token meant for somebody else (E14-S1)
        {"aud": None},
        {"exp": None},  # a token that never expires is not one of ours
        {"sub": None},
        {"sub": "not-a-uuid"},
    ],
    ids=["expired", "wrong-issuer", "wrong-audience", "no-audience", "no-expiry", "no-subject", "subject-not-a-uuid"],
)
async def test_a_token_with_wrong_claims_is_rejected(changes):
    key = SigningKey()
    verifier = verifier_for(FakeAuth(key))

    with pytest.raises(InvalidToken):
        await verifier.verify(key.token(**changes))


async def test_a_token_signed_by_another_key_is_rejected_even_with_a_known_kid():
    key, forger = SigningKey(), SigningKey()
    forger.kid = key.kid  # the forger copies the key id from a real token
    verifier = verifier_for(FakeAuth(key))

    with pytest.raises(InvalidToken):
        await verifier.verify(forger.token())


async def test_a_token_with_an_unknown_key_id_is_rejected():
    verifier = verifier_for(FakeAuth(SigningKey()))

    with pytest.raises(InvalidToken):
        await verifier.verify(SigningKey().token())


async def test_a_token_with_no_signature_is_rejected():
    key = SigningKey()
    verifier = verifier_for(FakeAuth(key))
    unsigned = jwt.encode({"sub": str(uuid4()), "iss": ISSUER, "exp": 4102444800}, None, algorithm="none")  # ty: ignore[invalid-argument-type]

    with pytest.raises(InvalidToken):
        await verifier.verify(unsigned)


async def test_a_token_signed_with_the_public_key_as_a_shared_secret_is_rejected():
    key = SigningKey()
    verifier = verifier_for(FakeAuth(key))
    public_pem = key.private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    # the old attack: the algorithm is switched to HS256 and the (public) key is used as the secret; built by hand,
    # because PyJWT itself refuses to sign like this
    def part(value: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    signing_input = (
        part({"alg": "HS256", "typ": "JWT", "kid": key.kid})
        + "."
        + part({"sub": str(uuid4()), "iss": ISSUER, "exp": 4102444800})
    )
    signature = hmac.new(public_pem, signing_input.encode(), hashlib.sha256).digest()
    forged = signing_input + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()

    with pytest.raises(InvalidToken):
        await verifier.verify(forged)


@pytest.mark.parametrize("token", ["", "garbage", "a.b.c"])
async def test_something_that_is_not_a_token_is_rejected(token):
    verifier = verifier_for(FakeAuth(SigningKey()))

    with pytest.raises(InvalidToken):
        await verifier.verify(token)


def test_the_token_is_taken_from_the_authorization_header():
    assert bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"
    assert bearer_token("bearer abc") == "abc"  # the scheme name is case-insensitive (RFC 9110)


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Basic abc", "abc"])
def test_a_header_without_a_bearer_token_is_rejected(header):
    with pytest.raises(InvalidToken):
        bearer_token(header)
