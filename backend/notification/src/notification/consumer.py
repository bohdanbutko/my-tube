"""The main of the `notification-consumer` container: python -m notification.consumer."""

import asyncio

from mytube_common.kafka import KafkaEventConsumer
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from notification.adapters.inbound.messaging.events import (
    IDENTITY_TOPIC,
    PROCESSING_TOPIC,
    READER_SCHEMAS,
    UPLOADS_TOPIC,
    event_handlers,
)
from notification.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from notification.adapters.outbound.smtp.mailer import SmtpMailer
from notification.application.notifications import Notifications
from notification.settings import ConsumerSettings
from notification.supervision import keep_running, run_process


async def run_consumer(settings: ConsumerSettings, stop: asyncio.Event) -> None:
    """Reads the topics until `stop` is set. When a handler fails (the database or the mail server is down) the event is
    not committed: the consumer stops, waits a little, and starts again, and the event is delivered again."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    mailer = SmtpMailer(settings.smtp_host, settings.smtp_port, settings.mail_from)
    notifications = Notifications(lambda: PostgresUnitOfWork(sessions), mailer)
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [IDENTITY_TOPIC, UPLOADS_TOPIC, PROCESSING_TOPIC],
        event_handlers(notifications),
        reader_schemas=READER_SCHEMAS,
    )
    try:
        await keep_running(lambda: consumer.run(stop), stop, "the consumer")
    finally:
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_consumer(ConsumerSettings(), stop))


if __name__ == "__main__":
    main()
