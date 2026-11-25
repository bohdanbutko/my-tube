"""The main of the `user-consumer` container: python -m user.consumer."""

import asyncio
from datetime import UTC, datetime

from mytube_common.kafka import KafkaEventConsumer, RetryPolicy
from mytube_common.process import keep_running, run_process
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from user.adapters.inbound.messaging.events import IDENTITY_TOPIC, READER_SCHEMAS, event_handlers
from user.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from user.application.create_profile import CreateProfile
from user.settings import ConsumerSettings


async def run_consumer(settings: ConsumerSettings, stop: asyncio.Event) -> None:
    """Reads `identity-events` from its first event until `stop` is set, so the users who signed up before this service
    existed get their profiles too. An event that cannot be handled goes to `identity-events.dlq` after a few
    attempts; a database that is down stops the consumer, which starts again, and the event is delivered again."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    create_profile = CreateProfile(lambda: PostgresUnitOfWork(sessions), lambda: datetime.now(UTC))
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [IDENTITY_TOPIC],
        event_handlers(create_profile),
        reader_schemas=READER_SCHEMAS,
        retry=RetryPolicy(),
    )
    try:
        await keep_running(lambda: consumer.run(stop), stop, "the consumer")
    finally:
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_consumer(ConsumerSettings(), stop))


if __name__ == "__main__":
    main()
