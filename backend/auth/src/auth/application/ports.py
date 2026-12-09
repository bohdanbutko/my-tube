from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, Self
from uuid import UUID

from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.events import DomainEvent
from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import RefreshToken


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str: ...

    async def verify(self, password_hash: str, password: str) -> bool: ...


@dataclass(frozen=True)
class AccessToken:
    value: str
    expires_in: int  # seconds


@dataclass(frozen=True)
class ServiceToken:
    client_id: str
    scopes: frozenset[str]


class AccessTokens(Protocol):
    def issue(self, account_id: UUID) -> AccessToken: ...

    def issue_service(self, client_id: str, scopes: frozenset[str]) -> AccessToken:
        """A token for a service (0045): it names the service and what it may do, and is no account's token."""
        ...

    def verify_service(self, value: str) -> ServiceToken:
        """The service a token of ours was issued to. Raises `InvalidAccessToken` for any other token."""
        ...

    def verify(self, value: str) -> UUID:
        """The account an access token of ours belongs to. Raises `InvalidAccessToken`."""
        ...


class ServiceClients(Protocol):
    def verify(self, client_id: str, secret: str) -> bool: ...


class AccountRepository(Protocol):
    async def find_by_email(self, email: Email) -> Account | None: ...

    async def find_by_id(self, account_id: UUID) -> Account | None: ...

    async def add(self, account: Account) -> None: ...

    async def update(self, account: Account) -> None:
        """Saves the new password hash or the new email of an account that exists. Raises `EmailAlreadyRegistered`."""
        ...


class RefreshTokenRepository(Protocol):
    async def add(self, token: RefreshToken) -> None: ...

    async def find_by_hash(self, token_hash: str) -> RefreshToken | None: ...

    async def update(self, token: RefreshToken) -> None:
        """Saves the revocation of a token that exists (the only thing about a token that changes)."""
        ...

    async def delete_expired(self, now: datetime) -> int:
        """Deletes the tokens whose time is over, revoked or not (a token that is used after it expired is refused
        either way); how many. A revoked token that is still alive stays: its reuse is how a theft is told."""
        ...

    async def revoke_all_of(self, account_id: UUID, now: datetime) -> None:
        """Revokes every token of the account that is not revoked yet: all its sessions end."""
        ...


class PasswordResetTokenRepository(Protocol):
    async def add(self, token: PasswordResetToken) -> None: ...

    async def is_usable(self, token_hash: str, now: datetime) -> bool:
        """Whether a link would work now (not used, not old), without spending it: so a new password is not hashed,
        which is slow, for a link that does not work."""
        ...

    async def delete_expired(self, now: datetime) -> int:
        """Deletes the tokens whose time is over, used or not; how many."""
        ...

    async def end_all_of(self, account_id: UUID, now: datetime) -> None:
        """Marks every link of the account that is not used as used: after the password or the email changed, a link
        that was asked for before must not work."""
        ...

    async def use(self, token_hash: str, now: datetime) -> PasswordResetToken | None:
        """Takes the token with this hash if it is not used and not expired, and marks it used, in one step: of two
        requests with the same token only one gets it. None for an unknown, used, or expired one."""
        ...


@dataclass(frozen=True)
class Limit:
    """`max_attempts` attempts within `window` lock the key for `lockout`."""

    max_attempts: int
    window: timedelta
    lockout: timedelta


class AttemptCounters(Protocol):
    async def locked_until(self, key: str) -> datetime | None:
        """When the lock of the key ends (the moment can be in the past); None if it was never locked."""
        ...

    async def record(self, key: str, now: datetime, limit: Limit) -> None:
        """Counts one attempt; the attempt that reaches the limit locks the key. In one step, so that two attempts
        at the same moment are both counted."""
        ...

    async def clear(self, key: str) -> None: ...

    async def delete_finished(self, started_before: datetime, now: datetime) -> int:
        """Deletes the counters whose window began before `started_before` and whose lock is over (or never was); how
        many."""
        ...


class Events(Protocol):
    """The events of the unit of work; they are saved together with its data (the outbox)."""

    def add(self, event: DomainEvent) -> None: ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def accounts(self) -> AccountRepository: ...

    @property
    def refresh_tokens(self) -> RefreshTokenRepository: ...

    @property
    def password_reset_tokens(self) -> PasswordResetTokenRepository: ...

    @property
    def attempts(self) -> AttemptCounters: ...

    @property
    def events(self) -> Events: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(self, *exception) -> None: ...

    async def commit(self) -> None: ...
