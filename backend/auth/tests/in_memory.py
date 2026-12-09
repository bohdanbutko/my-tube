"""In-memory implementations of the outbound ports (the rule for unit tests: no database, no mocks)."""

import hashlib
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Self
from uuid import UUID

from auth.application.errors import InvalidAccessToken
from auth.application.ports import AccessToken, Limit, ServiceToken
from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.events import DomainEvent
from auth.domain.password_reset_token import PasswordResetToken
from auth.domain.refresh_token import RefreshToken

NOW = datetime(2026, 10, 16, 12, 0, 0, tzinfo=UTC)
REFRESH_LIFETIME = timedelta(days=30)
REFRESH_GRACE = timedelta(seconds=10)
LIMITS_OUT_OF_THE_WAY = Limit(1000, timedelta(minutes=15), timedelta(minutes=15))
PASSWORD = "correct horse battery"  # a valid password for the tests


@dataclass
class InMemoryDatabase:
    """What is committed."""

    accounts: dict = field(default_factory=dict)
    refresh_tokens: dict = field(default_factory=dict)
    password_reset_tokens: dict = field(default_factory=dict)
    events: list[DomainEvent] = field(default_factory=list)
    attempts: dict = field(default_factory=dict)  # key -> (failures, window_started_at, locked_until)
    open_units_of_work: int = 0  # how many are inside `async with` now (each one holds a connection in real life)


class InMemoryAccountRepository:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: list[Account] = []

    async def find_by_email(self, email: Email) -> Account | None:
        known = [*self._database.accounts.values(), *self.staged]
        return next((account for account in known if account.email == email), None)

    async def add(self, account: Account) -> None:
        self.staged.append(account)

    async def find_by_id(self, account_id: UUID) -> Account | None:
        known = {account.id: account for account in self.database_accounts()}
        known.update({account.id: account for account in self.staged})
        return known.get(account_id)

    async def update(self, account: Account) -> None:
        self.staged.append(account)  # the same id: the commit keeps the last one

    def database_accounts(self) -> list[Account]:
        return list(self._database.accounts.values())


class InMemoryRefreshTokens:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict = {}  # the new and the changed tokens, by id
        self.deleted: set = set()

    async def add(self, token: RefreshToken) -> None:
        self.staged[token.id] = token

    async def find_by_hash(self, token_hash: str) -> RefreshToken | None:
        known = {**self._database.refresh_tokens, **self.staged}
        return next((token for token in known.values() if token.token_hash == token_hash), None)

    async def update(self, token: RefreshToken) -> None:
        self.staged[token.id] = token

    async def delete_expired(self, now: datetime) -> int:
        known = {**self._database.refresh_tokens, **self.staged}
        self.deleted |= {token.id for token in known.values() if token.expires_at <= now}
        return len(self.deleted)

    async def revoke_all_of(self, account_id: UUID, now: datetime) -> None:
        known = {**self._database.refresh_tokens, **self.staged}
        for token in known.values():
            if token.account_id == account_id:
                self.staged[token.id] = token.revoke(now)


class InMemoryPasswordResetTokens:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict = {}
        self.deleted: set = set()

    async def is_usable(self, token_hash: str, now: datetime) -> bool:
        known = {**self._database.password_reset_tokens, **self.staged}
        return any(token.token_hash == token_hash and token.is_usable(now) for token in known.values())

    async def delete_expired(self, now: datetime) -> int:
        known = {**self._database.password_reset_tokens, **self.staged}
        self.deleted |= {token.id for token in known.values() if token.expires_at <= now}
        return len(self.deleted)

    async def add(self, token: PasswordResetToken) -> None:
        self.staged[token.id] = token

    async def end_all_of(self, account_id: UUID, now: datetime) -> None:
        known = {**self._database.password_reset_tokens, **self.staged}
        for token in known.values():
            if token.account_id == account_id and token.used_at is None:
                self.staged[token.id] = replace(token, used_at=now)

    async def use(self, token_hash: str, now: datetime) -> PasswordResetToken | None:
        known = {**self._database.password_reset_tokens, **self.staged}
        found = next((token for token in known.values() if token.token_hash == token_hash), None)
        if found is None or not found.is_usable(now):
            return None
        self.staged[found.id] = replace(found, used_at=now)
        return found


class InMemoryAttempts:
    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.staged: dict = {}  # a changed key; None for a cleared one

    def _known(self) -> dict:
        return {**self._database.attempts, **self.staged}

    async def locked_until(self, key: str) -> datetime | None:
        counter = self._known().get(key)
        return counter[2] if counter else None

    async def record(self, key: str, now: datetime, limit) -> None:
        counter = self._known().get(key)
        if counter is None or counter[1] + limit.window <= now:
            failures, started, locked_until = 1, now, counter[2] if counter else None
        else:
            failures, started, locked_until = counter[0] + 1, counter[1], counter[2]
        if failures >= limit.max_attempts:
            locked_until = now + limit.lockout
        self.staged[key] = (failures, started, locked_until)

    async def clear(self, key: str) -> None:
        self.staged[key] = None

    async def delete_finished(self, started_before: datetime, now: datetime) -> int:
        finished = [
            key
            for key, counter in self._known().items()
            if counter is not None and counter[1] < started_before and (counter[2] is None or counter[2] <= now)
        ]
        for key in finished:
            self.staged[key] = None
        return len(finished)


class InMemoryEvents:
    def __init__(self) -> None:
        self.staged: list[DomainEvent] = []

    def add(self, event: DomainEvent) -> None:
        self.staged.append(event)


class InMemoryUnitOfWork:
    """Changes become visible in the database only on commit; leaving without a commit drops them."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self.accounts = InMemoryAccountRepository(database)
        self.refresh_tokens = InMemoryRefreshTokens(database)
        self.password_reset_tokens = InMemoryPasswordResetTokens(database)
        self.attempts = InMemoryAttempts(database)
        self.events = InMemoryEvents()

    async def __aenter__(self) -> Self:
        self._database.open_units_of_work += 1
        return self

    async def __aexit__(self, *_exception) -> None:
        self._database.open_units_of_work -= 1

    async def commit(self) -> None:
        self._database.accounts.update({account.id: account for account in self.accounts.staged})
        self._database.refresh_tokens.update(self.refresh_tokens.staged)
        self._database.password_reset_tokens.update(self.password_reset_tokens.staged)
        for token_id in self.refresh_tokens.deleted:
            self._database.refresh_tokens.pop(token_id, None)
        for token_id in self.password_reset_tokens.deleted:
            self._database.password_reset_tokens.pop(token_id, None)
        self._database.events.extend(self.events.staged)
        for key, counter in self.attempts.staged.items():
            if counter is None:
                self._database.attempts.pop(key, None)
            else:
                self._database.attempts[key] = counter


class FakePasswordHasher:
    def __init__(self) -> None:
        self.verifications = 0

    async def hash(self, password: str) -> str:
        return "hash-" + hashlib.sha256(password.encode()).hexdigest()

    async def verify(self, password_hash: str, password: str) -> bool:
        self.verifications += 1
        return password_hash == await self.hash(password)


class FakeAccessTokens:
    PREFIX = "access-token-of-"

    def issue(self, account_id) -> AccessToken:
        return AccessToken(value=f"{self.PREFIX}{account_id}", expires_in=900)

    def verify(self, value: str) -> UUID:
        if not value.startswith(self.PREFIX):
            raise InvalidAccessToken
        return UUID(value.removeprefix(self.PREFIX))

    SERVICE_PREFIX = "service-token-of-"

    def issue_service(self, client_id: str, scopes: frozenset[str]) -> AccessToken:
        return AccessToken(value=f"{self.SERVICE_PREFIX}{client_id}:{','.join(sorted(scopes))}", expires_in=900)

    def verify_service(self, value: str) -> ServiceToken:
        if not value.startswith(self.SERVICE_PREFIX):
            raise InvalidAccessToken
        client_id, _, scopes = value.removeprefix(self.SERVICE_PREFIX).partition(":")
        return ServiceToken(client_id, frozenset(filter(None, scopes.split(","))))


class FakeServiceClients:
    def __init__(self, secrets: dict[str, str]) -> None:
        self._secrets = secrets

    def verify(self, client_id: str, secret: str) -> bool:
        return self._secrets.get(client_id) == secret
