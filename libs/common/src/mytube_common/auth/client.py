import time
from collections.abc import Callable
from uuid import UUID

import httpx

EXPIRY_MARGIN = 30.0  # seconds: a token is replaced shortly before it expires, not after a request failed with it


class AuthUnavailable(Exception):
    """`auth` did not give what was asked for: it is down, it answers with an error, or it does not accept this
    service. Not the fault of the event being handled, so it is retried (E2-S8)."""


class AuthClient:
    """What a service asks of `auth`: the email of a user (0045). It logs in with its client id and secret, keeps the
    service token until shortly before it expires, and takes a new one when `auth` no longer accepts it."""

    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._credentials = {"client_id": client_id, "client_secret": client_secret}
        self._clock = clock
        self._token: str | None = None
        self._valid_until = 0.0

    async def email_of(self, user_id: UUID) -> str | None:
        """The email of the account, None when there is no such account."""
        try:
            response = await self._get_email(user_id)
            # `auth` no longer accepts the token (its signing key was replaced, say): one new token, one more try
            if response.status_code == httpx.codes.UNAUTHORIZED:
                self._token = None
                response = await self._get_email(user_id)
            if response.status_code == httpx.codes.NOT_FOUND:
                return None
            response.raise_for_status()
            return response.json()["email"]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise AuthUnavailable(str(error)) from error

    async def _get_email(self, user_id: UUID) -> httpx.Response:
        headers = {"Authorization": f"Bearer {await self._service_token()}"}
        return await self._http.get(f"{self._base_url}/accounts/{user_id}/email", headers=headers)

    async def _service_token(self) -> str:
        if self._token is None or self._clock() >= self._valid_until:
            response = await self._http.post(f"{self._base_url}/service-token", json=self._credentials)
            response.raise_for_status()
            body = response.json()
            self._token = body["access_token"]
            self._valid_until = self._clock() + body["expires_in"] - EXPIRY_MARGIN
        return self._token
