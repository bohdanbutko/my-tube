from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from auth.application.change_email import ChangeEmail
from auth.application.change_password import ChangePassword
from auth.application.errors import InvalidCredentials, InvalidRefreshToken, TooManyAttempts
from auth.application.login import Login, TokenPair
from auth.application.ports import Limit, UnitOfWork
from auth.application.refresh_access_token import RefreshAccessToken
from auth.application.register_account import RegisterAccount
from auth.application.request_password_reset import RequestPasswordReset
from auth.domain.secret import hash_secret


class CleanAttemptCounters:
    """Deletes the counters that have nothing left to say: their window is over and so is their lock (I-51). A counter
    younger than `window` may still count, so it stays."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime], window: timedelta):
        self._unit_of_work = unit_of_work
        self._now = now
        self._window = window

    async def __call__(self) -> int:
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            deleted = await unit_of_work.attempts.delete_finished(now - self._window, now)
            await unit_of_work.commit()
        return deleted


class AttemptLimiter:
    """Counts the attempts by a key (an email, an address) and refuses the keys that made too many."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime]):
        self._unit_of_work = unit_of_work
        self._now = now

    async def check(self, *keys: str) -> None:
        """Raises `TooManyAttempts` if any of the keys is locked; the answer is the longest wait."""
        now = self._now()
        async with self._unit_of_work() as unit_of_work:
            locks = [await unit_of_work.attempts.locked_until(key) for key in keys]
        waits = [lock - now for lock in locks if lock is not None and lock > now]
        if waits:
            raise TooManyAttempts(max(waits))

    async def record(self, key: str, limit: Limit) -> None:
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.attempts.record(key, self._now(), limit)
            await unit_of_work.commit()

    async def clear(self, key: str) -> None:
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.attempts.clear(key)
            await unit_of_work.commit()


class LimitedLogin:
    """A login that refuses an email, and an address, after too many wrong passwords (E14-S3).

    The check comes first and costs nothing, so a locked email gets the same refusal for any password. An email that
    does not exist is counted too, or the lock would tell the existing emails from the unknown ones.
    """

    def __init__(self, login: Login, limiter: AttemptLimiter, email_limit: Limit, address_limit: Limit):
        self._login = login
        self._limiter = limiter
        self._email_limit = email_limit
        self._address_limit = address_limit

    async def __call__(self, email: str, password: str, address: str) -> TokenPair:
        email_key = f"login-email:{hash_secret(email.strip().lower())}"  # the email itself is not kept
        address_key = f"login-address:{address}"
        await self._limiter.check(email_key, address_key)
        try:
            result = await self._login(email, password)
        except InvalidCredentials:
            await self._limiter.record(email_key, self._email_limit)
            await self._limiter.record(address_key, self._address_limit)
            raise
        await self._limiter.clear(email_key)
        return result


class LimitedRegisterAccount:
    """Sign-ups from one address are limited: every attempt counts, the successful ones too."""

    def __init__(self, register_account: RegisterAccount, limiter: AttemptLimiter, address_limit: Limit):
        self._register_account = register_account
        self._limiter = limiter
        self._address_limit = address_limit

    async def __call__(self, email: str, password: str, address: str) -> UUID:
        key = f"signup-address:{address}"
        await self._limiter.check(key)
        await self._limiter.record(key, self._address_limit)
        return await self._register_account(email, password)


class LimitedRefresh:
    """Refreshing with tokens that do not work is limited by address; a token that works is not counted."""

    def __init__(self, refresh_access_token: RefreshAccessToken, limiter: AttemptLimiter, address_limit: Limit):
        self._refresh_access_token = refresh_access_token
        self._limiter = limiter
        self._address_limit = address_limit

    async def __call__(self, refresh_token: str, address: str) -> TokenPair:
        key = f"refresh-address:{address}"
        await self._limiter.check(key)
        try:
            return await self._refresh_access_token(refresh_token)
        except InvalidRefreshToken:
            await self._limiter.record(key, self._address_limit)
            raise


async def _guarded_by_password_guesses(limiter: AttemptLimiter, limit: Limit, account_id: UUID, change) -> None:
    # One budget of wrong passwords for the account, whichever change they were tried on.
    key = f"password-check:{account_id}"
    await limiter.check(key)
    try:
        await change()
    except InvalidCredentials:
        await limiter.record(key, limit)
        raise
    await limiter.clear(key)


class LimitedChangePassword:
    """A signed-in user can try the current password only so many times: with a stolen access token the password would
    be guessed here otherwise. The check comes first and costs nothing, so a locked account gets the same refusal for
    any password."""

    def __init__(self, change_password: ChangePassword, limiter: AttemptLimiter, limit: Limit):
        self._change_password = change_password
        self._limiter = limiter
        self._limit = limit

    async def __call__(self, account_id: UUID, current_password: str, new_password: str) -> None:
        await _guarded_by_password_guesses(
            self._limiter,
            self._limit,
            account_id,
            lambda: self._change_password(account_id, current_password, new_password),
        )


class LimitedChangeEmail:
    """The same budget of wrong passwords as `LimitedChangePassword`: this change asks for the password too."""

    def __init__(self, change_email: ChangeEmail, limiter: AttemptLimiter, limit: Limit):
        self._change_email = change_email
        self._limiter = limiter
        self._limit = limit

    async def __call__(self, account_id: UUID, password: str, new_email: str) -> None:
        await _guarded_by_password_guesses(
            self._limiter, self._limit, account_id, lambda: self._change_email(account_id, password, new_email)
        )


class LimitedPasswordReset:
    """Asking for links is limited so that nobody can fill a mailbox with them (and the table with tokens). By address:
    `admit` refuses (429) when an address asks too often. By email: an email that got enough links is dropped without a
    word, as the answer to "is this email known" must be the same for every email."""

    def __init__(
        self,
        request_password_reset: RequestPasswordReset,
        limiter: AttemptLimiter,
        address_limit: Limit,
        email_limit: Limit,
    ):
        self._request_password_reset = request_password_reset
        self._limiter = limiter
        self._address_limit = address_limit
        self._email_limit = email_limit

    async def admit(self, address: str) -> None:
        """Raises `TooManyAttempts` when the address asked too often; every call counts."""
        key = f"reset-address:{address}"
        await self._limiter.check(key)
        await self._limiter.record(key, self._address_limit)

    async def __call__(self, email: str) -> None:
        key = f"reset-email:{hash_secret(email.strip().lower())}"  # the email itself is not kept
        try:
            await self._limiter.check(key)
        except TooManyAttempts:
            return
        await self._limiter.record(key, self._email_limit)
        await self._request_password_reset(email)
