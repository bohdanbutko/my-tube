import asyncio
import signal
from collections.abc import Mapping

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mytube_common.kafka import KafkaEventBroker
from mytube_common.observability import setup_logging
from mytube_common.outbox.publisher import OutboxPublisher


async def publish_outbox_until(
    stop: asyncio.Event,
    *,
    database_url: str,
    bootstrap_servers: str,
    registry_url: str,
    schemas: Mapping[str, str],
    batch_size: int = 100,
    interval: float = 1.0,
) -> None:
    """Publish the outbox of the database to Kafka until `stop` is set, then close what was opened."""
    engine = create_async_engine(database_url)
    broker = KafkaEventBroker(bootstrap_servers, registry_url, schemas)
    try:
        await OutboxPublisher(async_sessionmaker(engine), broker, batch_size, interval).run(stop)
    finally:
        await broker.close()
        await engine.dispose()


def run_outbox_publisher(
    *,
    database_url: str,
    bootstrap_servers: str,
    registry_url: str,
    schemas: Mapping[str, str],
    batch_size: int = 100,
    interval: float = 1.0,
) -> None:
    """The main of the outbox publisher process of a service: SIGTERM and SIGINT stop it after the current run."""
    setup_logging()
    asyncio.run(_run(database_url, bootstrap_servers, registry_url, schemas, batch_size, interval))


async def _run(database_url, bootstrap_servers, registry_url, schemas, batch_size, interval) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    await publish_outbox_until(
        stop,
        database_url=database_url,
        bootstrap_servers=bootstrap_servers,
        registry_url=registry_url,
        schemas=schemas,
        batch_size=batch_size,
        interval=interval,
    )
