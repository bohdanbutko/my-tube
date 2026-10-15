from typing import Protocol, Self

from auth.domain.account import Account
from auth.domain.email import Email
from auth.domain.events import DomainEvent


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str: ...


class AccountRepository(Protocol):
    async def find_by_email(self, email: Email) -> Account | None: ...

    async def add(self, account: Account) -> None: ...


class Events(Protocol):
    """The events of the unit of work; they are saved together with its data (the outbox)."""

    def add(self, event: DomainEvent) -> None: ...


class UnitOfWork(Protocol):
    """One transaction: the changes are made visible by `commit`, leaving the block without it drops them."""

    @property
    def accounts(self) -> AccountRepository: ...

    @property
    def events(self) -> Events: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(self, *exception) -> None: ...

    async def commit(self) -> None: ...
