import pytest
from in_memory import NOW, REFRESH_LIFETIME, FakeAccessTokens, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.login import Login
from auth.application.register_account import RegisterAccount


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def hasher() -> FakePasswordHasher:
    return FakePasswordHasher()


@pytest.fixture
def register_account(database: InMemoryDatabase, hasher: FakePasswordHasher) -> RegisterAccount:
    return RegisterAccount(lambda: InMemoryUnitOfWork(database), hasher, lambda: NOW)


@pytest.fixture
def login(database: InMemoryDatabase, hasher: FakePasswordHasher) -> Login:
    return Login(lambda: InMemoryUnitOfWork(database), hasher, FakeAccessTokens(), lambda: NOW, REFRESH_LIFETIME)
