import time
from collections.abc import Iterator

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

USER = "processing"
PASSWORD = "processing-password"


@pytest.fixture(scope="session")
def rabbitmq_url() -> Iterator[str]:
    """One real RabbitMQ (the broker of the stack) for the whole run."""
    container = (
        DockerContainer("rabbitmq:4.3.7-management-alpine")
        .with_exposed_ports(5672)
        .with_env("RABBITMQ_DEFAULT_USER", USER)
        .with_env("RABBITMQ_DEFAULT_PASS", PASSWORD)
        .waiting_for(LogMessageWaitStrategy("Server startup complete").with_startup_timeout(90))
    )
    with container:
        time.sleep(0.5)
        yield f"amqp://{USER}:{PASSWORD}@{container.get_container_host_ip()}:{container.get_exposed_port(5672)}/"
