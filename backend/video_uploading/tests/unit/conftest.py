import pytest
from in_memory import LIMITS, NOW, FakeStorage, InMemoryDatabase, InMemoryUnitOfWork

from video_uploading.application.start_upload import StartUpload


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def start_upload(database: InMemoryDatabase, storage: FakeStorage) -> StartUpload:
    return StartUpload(lambda: InMemoryUnitOfWork(database), storage, lambda: NOW, LIMITS)
