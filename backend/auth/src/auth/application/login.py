import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from auth.application.errors import InvalidCredentials
from auth.application.ports import AccessToken, AccessTokens, PasswordHasher, UnitOfWork
from auth.domain.email import Email
from auth.domain.errors import InvalidEmail, InvalidPassword
from auth.domain.password import Password
from auth.domain.refresh_token import RefreshToken


@dataclass(frozen=True)
class LoginResult:
    access_token: AccessToken
    refresh_token: str  # the secret; only its hash is stored


class Login:
    def __init__(
        self,
        unit_of_work: Callable[[], UnitOfWork],
        hasher: PasswordHasher,
        access_tokens: AccessTokens,
        now: Callable[[], datetime],
        refresh_lifetime: timedelta,
    ):
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._access_tokens = access_tokens
        self._now = now
        self._refresh_lifetime = refresh_lifetime
        self._dummy_hash: str | None = None

    async def __call__(self, email: str, password: str) -> LoginResult:
        try:
            email_address, plain_password = Email(email), Password(password)
        except (InvalidEmail, InvalidPassword) as error:
            # No account can have such an email or password; the answer is the same as for any wrong pair.
            raise InvalidCredentials from error
        dummy_hash = await self._dummy()  # made before the lookup, so the first request costs the same for all
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_email(email_address)
        # The connection is back in the pool before the slow check: Argon2 would hold it for a long time.
        # An unknown email is verified against the dummy hash too: the check is slow on purpose, and a quick
        # answer would tell the existing emails from the unknown ones.
        password_hash = account.password_hash if account else dummy_hash
        verified = await self._hasher.verify(password_hash, plain_password.value)
        if account is None or not verified:
            raise InvalidCredentials
        token, secret = RefreshToken.issue(account.id, self._now(), self._refresh_lifetime)
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.refresh_tokens.add(token)
            await unit_of_work.commit()
        return LoginResult(self._access_tokens.issue(account.id), secret)

    async def _dummy(self) -> str:
        if self._dummy_hash is None:
            self._dummy_hash = await self._hasher.hash(secrets.token_urlsafe())
        return self._dummy_hash
