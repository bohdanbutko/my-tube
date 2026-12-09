import asyncio

import pytest

from mytube_common.auth import JwksClient, JwksUnavailable, UnknownKey
from mytube_common.testing.auth import JWKS_URL, Clock, FakeAuth, SigningKey

TTL = 300
MIN_INTERVAL = 30


def client_for(auth: FakeAuth, clock: Clock) -> JwksClient:
    return JwksClient(JWKS_URL, auth.http(), ttl=TTL, min_refetch_interval=MIN_INTERVAL, clock=clock)


async def test_concurrent_first_requests_share_one_fetch():
    key = SigningKey()
    auth = FakeAuth(key)
    jwks = client_for(auth, Clock())

    await asyncio.gather(*(jwks.key_for(key.kid) for _ in range(10)))

    assert auth.requests == 1


async def test_keys_are_fetched_again_after_the_ttl():
    key = SigningKey()
    auth, clock = FakeAuth(key), Clock()
    jwks = client_for(auth, clock)
    await jwks.key_for(key.kid)

    clock.advance(TTL + 1)
    await jwks.key_for(key.kid)

    assert auth.requests == 2


async def test_a_key_that_appears_later_is_found_by_fetching_again():
    old, new = SigningKey(), SigningKey()
    auth, clock = FakeAuth(old), Clock()
    jwks = client_for(auth, clock)
    await jwks.key_for(old.kid)
    auth.keys.append(new)  # auth rotated its key

    clock.advance(MIN_INTERVAL + 1)

    assert (await jwks.key_for(new.kid))["kid"] == new.kid


async def test_unknown_key_ids_cannot_make_the_service_hammer_auth():
    key = SigningKey()
    auth, clock = FakeAuth(key), Clock()
    jwks = client_for(auth, clock)
    await jwks.key_for(key.kid)

    for index in range(50):
        with pytest.raises(UnknownKey):
            await jwks.key_for(f"random-{index}")

    assert auth.requests == 1  # the cache is younger than the minimum interval

    clock.advance(MIN_INTERVAL + 1)
    for index in range(50):
        with pytest.raises(UnknownKey):
            await jwks.key_for(f"other-{index}")

    assert auth.requests == 2  # one more, not fifty


async def test_when_auth_is_down_the_keys_already_known_keep_working():
    key = SigningKey()
    auth, clock = FakeAuth(key), Clock()
    jwks = client_for(auth, clock)
    await jwks.key_for(key.kid)
    auth.down = True

    clock.advance(TTL + 1)

    assert (await jwks.key_for(key.kid))["kid"] == key.kid


async def test_when_auth_is_down_and_no_key_is_known_the_error_says_so():
    auth = FakeAuth(SigningKey())
    auth.down = True
    jwks = client_for(auth, Clock())

    with pytest.raises(JwksUnavailable):  # not UnknownKey: a service must answer 503, not 401
        await jwks.key_for("any")


async def test_when_auth_is_down_and_no_key_is_known_it_is_not_asked_again_before_the_minimum_interval():
    auth, clock = FakeAuth(SigningKey()), Clock()
    auth.down = True
    jwks = client_for(auth, clock)

    for _ in range(20):
        with pytest.raises(JwksUnavailable):  # every request says "cannot be checked now", none says "unknown key"
            await jwks.key_for("any")

    assert auth.requests == 1  # not one request of `auth` for each request that came

    clock.advance(MIN_INTERVAL + 1)
    with pytest.raises(JwksUnavailable):
        await jwks.key_for("any")
    assert auth.requests == 2


async def test_when_auth_comes_back_the_keys_are_found_after_the_minimum_interval():
    key = SigningKey()
    auth, clock = FakeAuth(key), Clock()
    auth.down = True
    jwks = client_for(auth, clock)
    with pytest.raises(JwksUnavailable):
        await jwks.key_for(key.kid)

    auth.down = False
    clock.advance(MIN_INTERVAL + 1)

    assert (await jwks.key_for(key.kid))["kid"] == key.kid
