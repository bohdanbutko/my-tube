from collections.abc import Callable
from datetime import datetime, timedelta

from auth.application.ports import UnitOfWork
from auth.domain.email import Email
from auth.domain.errors import InvalidEmail
from auth.domain.events import PasswordResetRequested
from auth.domain.password_reset_token import PasswordResetToken


class RequestPasswordReset:
    """Somebody asks for a link to set a new password. For an account that exists a token is made and the event with the
    link is saved (the outbox): `notification` emails it. For an email that is unknown, or cannot exist, nothing is
    made and nothing is said: the caller must not be able to tell the two apart."""

    def __init__(
        self, unit_of_work: Callable[[], UnitOfWork], now: Callable[[], datetime], lifetime: timedelta, link: str
    ):
        self._unit_of_work = unit_of_work
        self._now = now
        self._lifetime = lifetime
        self._link = link  # the page of the client that sets the new password; the secret is added as `?token=`

    async def __call__(self, email: str) -> None:
        try:
            address = Email(email)
        except InvalidEmail:
            return
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_email(address)
            if account is None:
                return
            token, secret = PasswordResetToken.issue(account.id, self._now(), self._lifetime)
            await unit_of_work.password_reset_tokens.add(token)
            unit_of_work.events.add(PasswordResetRequested(account.id, account.email, f"{self._link}?token={secret}"))
            await unit_of_work.commit()
