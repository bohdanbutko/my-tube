"""The main of the `video-processing-consumer` container: python -m video_processing.consumer."""

import asyncio
from datetime import UTC, datetime, timedelta

from mytube_common.kafka import KafkaEventConsumer, RetryPolicy
from mytube_common.process import keep_running, run_every, run_process
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_processing.adapters.inbound.kafka.processing_retry_requested import (
    EVENT_TYPE as RETRY_EVENT_TYPE,
)
from video_processing.adapters.inbound.kafka.processing_retry_requested import (
    READER_SCHEMA as RETRY_READER_SCHEMA,
)
from video_processing.adapters.inbound.kafka.processing_retry_requested import processing_retry_requested_handler
from video_processing.adapters.inbound.kafka.video_uploaded import (
    EVENT_TYPE,
    READER_SCHEMA,
    TOPIC,
    video_uploaded_handler,
)
from video_processing.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from video_processing.adapters.outbound.rabbitmq.job_queue import RabbitMqJobQueue
from video_processing.application.enqueue_transcoding import EnqueueTranscoding
from video_processing.application.errors import QueueUnavailable
from video_processing.application.requeue_stale_jobs import RequeueStaleJobs
from video_processing.application.retry_transcoding import RetryTranscoding
from video_processing.settings import ConsumerSettings


async def run_consumer(settings: ConsumerSettings, stop: asyncio.Event) -> None:
    """Reads `video-uploads` until `stop` is set. When a handler fails (the queue is down, the database is) the event is
    not committed: the consumer stops, waits a little, and starts again, and the event is delivered again."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    queue = RabbitMqJobQueue(settings.rabbitmq_url)
    enqueue = EnqueueTranscoding(lambda: PostgresUnitOfWork(sessions), queue, lambda: datetime.now(UTC))
    retry = RetryTranscoding(lambda: PostgresUnitOfWork(sessions), queue, lambda: datetime.now(UTC))
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [TOPIC],
        {EVENT_TYPE: video_uploaded_handler(enqueue), RETRY_EVENT_TYPE: processing_retry_requested_handler(retry)},
        reader_schemas={EVENT_TYPE: READER_SCHEMA, RETRY_EVENT_TYPE: RETRY_READER_SCHEMA},
        # An event that cannot be handled goes to `video-uploads.dlq` after a few attempts. A queue or a database that
        # is down is not a poison (the consumer stops, starts again, and the event is delivered again).
        retry=RetryPolicy(transient=(QueueUnavailable,)),
    )
    requeue = RequeueStaleJobs(
        lambda: PostgresUnitOfWork(sessions),
        queue,
        lambda: datetime.now(UTC),
        timedelta(minutes=settings.requeue_after_minutes),
    )
    requeueing = asyncio.create_task(run_every(settings.requeue_every_seconds, requeue))
    try:
        await keep_running(lambda: consumer.run(stop), stop, "the consumer")
    finally:
        requeueing.cancel()
        await queue.close()
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_consumer(ConsumerSettings(), stop))


if __name__ == "__main__":
    main()
