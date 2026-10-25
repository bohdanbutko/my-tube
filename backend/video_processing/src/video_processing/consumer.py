"""The main of the `video-processing-consumer` container: python -m video_processing.consumer."""

import asyncio
import logging
import signal
from datetime import UTC, datetime

from mytube_common.kafka import KafkaEventConsumer
from mytube_common.observability import setup_logging
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_processing.adapters.inbound.kafka.video_uploaded import (
    EVENT_TYPE,
    READER_SCHEMA,
    TOPIC,
    video_uploaded_handler,
)
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.adapters.outbound.rabbitmq.job_queue import RabbitMqJobQueue
from video_processing.application.enqueue_transcoding import EnqueueTranscoding
from video_processing.settings import ConsumerSettings

log = logging.getLogger(__name__)

RETRY_PAUSE = 5  # seconds before the consumer starts again after it stopped on an error


async def run_consumer(settings: ConsumerSettings, stop: asyncio.Event) -> None:
    """Reads `video-uploads` until `stop` is set. When a handler fails (the queue is down, the database is) the event is
    not committed: the consumer stops, waits a little, and starts again, and the event is delivered again."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    queue = RabbitMqJobQueue(settings.rabbitmq_url)
    enqueue = EnqueueTranscoding(
        lambda: PostgresUnitOfWork(sessions, settings.processed_bucket), queue, lambda: datetime.now(UTC)
    )
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [TOPIC],
        {EVENT_TYPE: video_uploaded_handler(enqueue)},
        reader_schemas={EVENT_TYPE: READER_SCHEMA},
    )
    try:
        while not stop.is_set():
            try:
                await consumer.run(stop)
            except Exception:
                log.exception("the consumer stopped on an error; it starts again in %s seconds", RETRY_PAUSE)
                try:
                    await asyncio.wait_for(stop.wait(), timeout=RETRY_PAUSE)
                except TimeoutError:
                    pass
    finally:
        await queue.close()
        await engine.dispose()


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    await run_consumer(ConsumerSettings(), stop)


def main() -> None:
    setup_logging()
    asyncio.run(_main())


if __name__ == "__main__":
    main()
