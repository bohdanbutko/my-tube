import pytest
from in_memory import NOW, FakePasswordHasher, InMemoryDatabase, InMemoryUnitOfWork

from auth.application.register_account import RegisterAccount


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def register_account(database: InMemoryDatabase) -> RegisterAccount:
    return RegisterAccount(lambda: InMemoryUnitOfWork(database), FakePasswordHasher(), lambda: NOW)
