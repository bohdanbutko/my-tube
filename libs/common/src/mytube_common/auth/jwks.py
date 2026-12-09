import asyncio
import time
from collections.abc import Callable
from typing import Any

import httpx

DEFAULT_TTL = 300.0  # the same as the Cache-Control of the JWKS endpoint of auth
DEFAULT_MIN_REFETCH_INTERVAL = 30.0


class UnknownKey(Exception):
    """No key of auth has this `kid`: the token was not signed by auth."""


class JwksUnavailable(Exception):
    """Auth could not be asked and no key is known yet. Not the fault of the token: a service answers 503, not 401."""


class JwksClient:
    """The public keys of auth (a JWKS), found by `kid` and cached, so verifying a token does not call auth.

    The keys are fetched again when the TTL has passed, and when a token names a key nobody knows (auth rotated its
    key), but not more often than `min_refetch_interval`: tokens with made-up key ids must not turn into requests
    to auth. When auth cannot be reached the keys already known stay in use (a revoked key stays trusted for as long
    as auth is down; a key is replaced by publishing the new one next to it, so the old one is not revoked in a hurry).
    """

    def __init__(
        self,
        url: str,
        http: httpx.AsyncClient,
        ttl: float = DEFAULT_TTL,
        min_refetch_interval: float = DEFAULT_MIN_REFETCH_INTERVAL,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._url = url
        self._http = http
        self._ttl = ttl
        self._min_refetch_interval = min_refetch_interval
        self._clock = clock
        self._keys: dict[str, dict[str, Any]] = {}
        self._fetched_at: float | None = None  # when the keys were last had (or kept, when auth could not be asked)
        self._last_attempt: float | None = None  # when auth was last asked, whatever came of it
        self._lock = asyncio.Lock()

    async def key_for(self, kid: str) -> dict[str, Any]:
        if kid in self._keys and not self._expired():
            return self._keys[kid]
        async with self._lock:  # requests that arrive together share one fetch
            if kid in self._keys and not self._expired():
                return self._keys[kid]
            if self._may_fetch():
                await self._fetch()
        if kid in self._keys:
            return self._keys[kid]
        if not self._keys:
            raise JwksUnavailable("the keys of auth are not known yet")  # not a made-up key id: nothing is known
        raise UnknownKey(kid)

    def _age(self) -> float:
        return float("inf") if self._fetched_at is None else self._clock() - self._fetched_at

    def _expired(self) -> bool:
        return self._age() >= self._ttl

    def _may_fetch(self) -> bool:
        # Counted from the last attempt, not from the last success: while auth is down and no key is known, a request
        # that comes must not be one more call to auth.
        since = float("inf") if self._last_attempt is None else self._clock() - self._last_attempt
        return since >= self._min_refetch_interval

    async def _fetch(self) -> None:
        self._last_attempt = self._clock()
        try:
            response = await self._http.get(self._url)
            response.raise_for_status()
            keys = {key["kid"]: key for key in response.json()["keys"]}
        except (httpx.HTTPError, KeyError, ValueError) as error:
            if not self._keys:
                raise JwksUnavailable(str(error)) from error
            keys = self._keys  # keep the known keys and try again after the minimum interval
        self._keys = keys
        self._fetched_at = self._clock()
