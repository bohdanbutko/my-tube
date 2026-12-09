import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mytube_common.kafka import KafkaEventBroker
from mytube_common.outbox.publisher import OutboxPublisher
from mytube_common.process import run_process


@dataclass(frozen=True)
class OutboxPublisherConfig:
    database_url: str
    bootstrap_servers: str
    registry_url: str
    schemas: Mapping[str, str]  # by the full record name, see `load_schemas`
    batch_size: int = 100
    interval: float = 1.0  # the pause, in seconds, when there is nothing to publish or a run failed
    heartbeat_file: Path = Path("/tmp/outbox-publisher.alive")  # touched by every run, see the liveness probe
    retention: timedelta | None = timedelta(days=7)  # how long a published event stays in the table; None for ever


async def publish_outbox_until(stop: asyncio.Event, config: OutboxPublisherConfig) -> None:
    """Publish the outbox of the database to Kafka until `stop` is set, then close what was opened."""
    engine = create_async_engine(config.database_url)
    broker = KafkaEventBroker(config.bootstrap_servers, config.registry_url, config.schemas)
    try:
        await OutboxPublisher(
            async_sessionmaker(engine),
            broker,
            config.batch_size,
            config.interval,
            heartbeat_file=config.heartbeat_file,
            retention=config.retention,
        ).run(stop)
    finally:
        await broker.close()
        await engine.dispose()


def run_outbox_publisher(config: OutboxPublisherConfig) -> None:
    """The main of the outbox publisher process of a service: SIGTERM and SIGINT stop it after the current run."""
    run_process(lambda stop: publish_outbox_until(stop, config))
