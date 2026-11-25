from collections.abc import AsyncGenerator, Iterator
from dataclasses import dataclass

import httpx2
import pytest
from alembic import command
from alembic_support import alembic_config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

MAILPIT_IMAGE = "axllent/mailpit:v1.33.1"  # the image of docker-compose.yml


@dataclass(frozen=True)
class Mailpit:
    """A mail server that keeps what it gets: the tests read the mailbox through its API."""

    host: str
    smtp_port: int
    api_url: str

    def messages(self) -> list[dict]:
        return httpx2.get(f"{self.api_url}/api/v1/messages").json()["messages"]

    def clear(self) -> None:
        httpx2.delete(f"{self.api_url}/api/v1/messages")

    def text_of(self, message: dict) -> str:
        return httpx2.get(f"{self.api_url}/api/v1/message/{message['ID']}").json()["Text"]


@pytest.fixture(scope="session")
def mailpit_server() -> Iterator[Mailpit]:
    container = (
        DockerContainer(MAILPIT_IMAGE)
        .with_exposed_ports(1025, 8025)
        .waiting_for(HttpWaitStrategy(8025, "/api/v1/info").for_status_code(200).with_startup_timeout(60))
    )
    with container:
        yield Mailpit(
            "localhost", int(container.get_exposed_port(1025)), f"http://localhost:{container.get_exposed_port(8025)}"
        )


@pytest.fixture
def mailpit(mailpit_server: Mailpit) -> Mailpit:
    mailpit_server.clear()
    return mailpit_server


@pytest.fixture(scope="session")
def database_url(postgres_url: str) -> str:
    """The Postgres of the run with the schema made by the real migrations."""
    command.upgrade(alembic_config(postgres_url), "head")
    return postgres_url


@pytest.fixture
async def engine(database_url: str) -> AsyncGenerator[AsyncEngine]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    yield engine
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE emails, videos, notifications, reset_emails"))
    await engine.dispose()
