import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from opentelemetry import metrics
from opentelemetry.metrics import MeterProvider, Observation
from sqlalchemy import RowMapping, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mytube_common.events import EventEnvelope
from mytube_common.outbox.broker import EventBroker
from mytube_common.outbox.table import OUTBOX

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Publishes the events saved in the outbox to the broker, oldest first (0030).

    An event that is published stays in the table for `retention` (to look at what was sent), and then it is deleted,
    every `purge_interval` seconds; without it the table would grow for ever. An event that is not published is never
    deleted. `retention=None` keeps everything."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        broker: EventBroker,
        batch_size: int = 100,
        interval: float = 1.0,
        meter_provider: MeterProvider | None = None,
        clock: Callable[[], float] = time.time,
        heartbeat_file: Path | None = None,
        retention: timedelta | None = timedelta(days=7),
        purge_interval: float = 3600.0,
    ):
        self._session_factory = session_factory
        self._broker = broker
        self._batch_size = batch_size
        self._interval = interval  # the pause, in seconds, when there is nothing to publish or a run failed
        self._clock = clock
        self._heartbeat_file = heartbeat_file  # touched by every run: a liveness probe looks at its age
        self._retention = retention
        self._purge_interval = purge_interval
        self._last_purge: float | None = None
        self._waiting = 0
        self._oldest: datetime | None = None  # when the oldest event that is not published yet was made
        self._last_run = clock()
        meter = (meter_provider or metrics.get_meter_provider()).get_meter("mytube_common.outbox")
        meter.create_observable_gauge(
            "mytube.outbox.unpublished",
            callbacks=[lambda _options: [Observation(self._waiting)]],
            unit="{event}",
            description="Events saved in the outbox that are not published yet (a backlog means the broker is down)",
        )
        # Both are worked out when they are read, so a publisher that hangs shows them growing instead of freezing.
        meter.create_observable_gauge(
            "mytube.outbox.oldest_unpublished_age",
            callbacks=[lambda _options: [Observation(self._oldest_age())]],
            unit="s",
            description="How long the oldest event that is not published has been waiting (0 when none waits)",
        )
        meter.create_observable_gauge(
            "mytube.outbox.last_run_age",
            callbacks=[lambda _options: [Observation(self._clock() - self._last_run)]],
            unit="s",
            description="Seconds since the publisher last went round its loop (a stuck publisher makes it grow)",
        )

    def _oldest_age(self) -> float:
        return 0 if self._oldest is None else max(0.0, self._clock() - self._oldest.timestamp())

    async def run(self, stop: asyncio.Event) -> None:
        """Publish until `stop` is set. A failed run is logged and tried again after the pause."""
        while not stop.is_set():
            try:
                full_batch = await self.publish_pending() == self._batch_size
            except Exception:
                logger.exception("publishing from the outbox failed")
                full_batch = False
            self._last_run = self._clock()
            if self._heartbeat_file:
                self._heartbeat_file.touch()
            await self._purge_when_due()
            if not full_batch:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self._interval)

    async def _purge_when_due(self) -> None:
        now = self._clock()
        if self._last_purge is not None and now - self._last_purge < self._purge_interval:
            return
        self._last_purge = now
        try:
            if deleted := await self.purge_published():
                logger.info("deleted the published events that were older than the retention", extra={"count": deleted})
        except Exception:
            logger.exception("deleting the old events from the outbox failed")

    async def purge_published(self) -> int:
        """Deletes the events that were published longer ago than the retention; how many. Never an event that is not
        published."""
        if self._retention is None:
            return 0
        cutoff = datetime.fromtimestamp(self._clock(), UTC) - self._retention
        async with self._session_factory() as session, session.begin():
            result = await session.execute(delete(OUTBOX).where(OUTBOX.c.published_at < cutoff))
        return result.rowcount  # ty: ignore[unresolved-attribute]

    async def publish_pending(self) -> int:
        """One run: publish up to `batch_size` unpublished events. Returns how many were published.

        On the first failure the run stops: what was published before it stays marked, nothing after it is
        published, and the error is raised once the marks are saved.
        """
        failure: Exception | None = None
        published = 0
        async with self._session_factory() as session, session.begin():
            query = (
                select(OUTBOX)
                .where(OUTBOX.c.published_at.is_(None))
                .order_by(OUTBOX.c.seq)
                .limit(self._batch_size)
                .with_for_update(skip_locked=True)
            )
            for row in (await session.execute(query)).mappings():
                try:
                    await self._broker.publish(row["topic"], _envelope(row))
                except Exception as error:
                    failure = error
                    break
                await session.execute(update(OUTBOX).where(OUTBOX.c.seq == row["seq"]).values(published_at=func.now()))
                published += 1
        async with self._session_factory() as session:
            query = select(func.count()).select_from(OUTBOX).where(OUTBOX.c.published_at.is_(None))
            self._waiting = (await session.execute(query)).scalar_one()
            query = select(func.min(OUTBOX.c.time)).where(OUTBOX.c.published_at.is_(None))
            self._oldest = (await session.execute(query)).scalar_one()
        if failure:
            raise failure
        return published


def _envelope(row: RowMapping) -> EventEnvelope:
    # the database returns the time in the session's time zone
    return EventEnvelope(
        row["id"],
        row["type"],
        row["source"],
        row["time"].astimezone(UTC),
        row["key"],
        row["payload"],
        row["traceparent"],
    )
