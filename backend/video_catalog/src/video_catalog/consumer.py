"""The main of the `video-catalog-consumer` container: python -m video_catalog.consumer."""

import asyncio

from mytube_common.kafka import KafkaEventConsumer, RetryPolicy
from mytube_common.process import keep_running, run_process
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_catalog.application.commands.mark_video_failed import MarkVideoFailedHandler
from video_catalog.application.commands.mark_video_ready import MarkVideoReadyHandler
from video_catalog.application.commands.register_uploaded_video import RegisterUploadedVideoHandler
from video_catalog.application.commands.restart_processing import RestartProcessingHandler
from video_catalog.domain.errors import ConcurrentChange
from video_catalog.infrastructure.postgres.unit_of_work import PostgresUnitOfWork
from video_catalog.presentation.messaging.video_events import (
    PROCESSING_TOPIC,
    READER_SCHEMAS,
    UPLOADS_TOPIC,
    video_event_handlers,
)
from video_catalog.settings import ConsumerSettings


async def run_consumer(settings: ConsumerSettings, stop: asyncio.Event) -> None:
    """Reads the topics until `stop` is set. When the database is down the event is not committed: the consumer stops,
    waits a little, and starts again, and the event is delivered again."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    def unit_of_work() -> PostgresUnitOfWork:
        return PostgresUnitOfWork(sessions)

    handlers = video_event_handlers(
        RegisterUploadedVideoHandler(unit_of_work),
        MarkVideoReadyHandler(unit_of_work),
        MarkVideoFailedHandler(unit_of_work),
        RestartProcessingHandler(unit_of_work),
    )
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [UPLOADS_TOPIC, PROCESSING_TOPIC],
        handlers,
        reader_schemas=READER_SCHEMAS,
        # An event that cannot be handled goes to `<topic>.dlq` after a few attempts; a database that is down, or a
        # video that others keep changing, is not a poison (the consumer stops and the event is delivered again).
        retry=RetryPolicy(transient=(ConcurrentChange,)),
    )
    try:
        await keep_running(lambda: consumer.run(stop), stop, "the consumer")
    finally:
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_consumer(ConsumerSettings(), stop))


if __name__ == "__main__":
    main()
