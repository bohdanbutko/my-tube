"""The main of the `notification-consumer` container: python -m notification.consumer."""

import asyncio
from datetime import UTC, datetime

import httpx
from aiosmtplib import SMTPException
from mytube_common.auth import AuthClient, AuthUnavailable
from mytube_common.kafka import KafkaEventConsumer, RetryPolicy
from mytube_common.process import keep_running, run_every, run_process
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from notification.adapters.inbound.messaging.events import (
    PROCESSING_TOPIC,
    READER_SCHEMAS,
    RESETS_TOPIC,
    UPLOADS_TOPIC,
    event_handlers,
)
from notification.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from notification.adapters.outbound.smtp.mailer import SmtpMailer
from notification.application.clean_old_notifications import CleanOldNotifications
from notification.application.notifications import Notifications
from notification.settings import ConsumerSettings

AUTH_TIMEOUT = 5  # seconds; an `auth` that does not answer is as good as one that is down

# An event that cannot be handled goes to `<topic>.dlq` after a few attempts. A mail server that is down is not a poison
# (like a database that is down): the consumer stops, starts again, and the event is delivered again.
RETRY = RetryPolicy(transient=(SMTPException, AuthUnavailable))


async def run_consumer(
    settings: ConsumerSettings, stop: asyncio.Event, auth_http: httpx.AsyncClient | None = None
) -> None:
    """Reads the topics until `stop` is set. When a handler fails (the database or the mail server is down) the event is
    not committed: the consumer stops, waits a little, and starts again, and the event is delivered again.
    `auth_http` is the HTTP client that asks `auth`; the tests give one with a fake `auth` behind it."""
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    mailer = SmtpMailer(
        settings.smtp_host,
        settings.smtp_port,
        settings.mail_from,
        security=settings.smtp_security,
        username=settings.smtp_username,
        password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
    )
    http = auth_http or httpx.AsyncClient(timeout=AUTH_TIMEOUT)
    auth = AuthClient(settings.auth_url, http, settings.auth_client_id, settings.auth_client_secret.get_secret_value())
    notifications = Notifications(lambda: PostgresUnitOfWork(sessions), mailer, auth)
    consumer = KafkaEventConsumer(
        settings.kafka_bootstrap_servers,
        settings.schema_registry_url,
        settings.consumer_group,
        [RESETS_TOPIC, UPLOADS_TOPIC, PROCESSING_TOPIC],
        event_handlers(notifications),
        reader_schemas=READER_SCHEMAS,
        retry=RETRY,
    )
    clean = CleanOldNotifications(lambda: PostgresUnitOfWork(sessions), lambda: datetime.now(UTC), settings.retention)
    cleaning = asyncio.create_task(run_every(settings.cleanup_interval.total_seconds(), clean))
    try:
        await keep_running(lambda: consumer.run(stop), stop, "the consumer")
    finally:
        cleaning.cancel()
        await http.aclose()
        await engine.dispose()


def main() -> None:
    run_process(lambda stop: run_consumer(ConsumerSettings(), stop))


if __name__ == "__main__":
    main()
