import asyncio
import contextlib
import logging
from datetime import UTC

from opentelemetry import metrics
from opentelemetry.metrics import MeterProvider, Observation
from sqlalchemy import RowMapping, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mytube_common.events import EventEnvelope
from mytube_common.outbox.broker import EventBroker
from mytube_common.outbox.table import OUTBOX

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Publishes the events saved in the outbox to the broker, oldest first (0030)."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        broker: EventBroker,
        batch_size: int = 100,
        interval: float = 1.0,
        meter_provider: MeterProvider | None = None,
    ):
        self._session_factory = session_factory
        self._broker = broker
        self._batch_size = batch_size
        self._interval = interval  # the pause, in seconds, when there is nothing to publish or a run failed
        self._waiting = 0
        (meter_provider or metrics.get_meter_provider()).get_meter("mytube_common.outbox").create_observable_gauge(
            "mytube.outbox.unpublished",
            callbacks=[lambda _options: [Observation(self._waiting)]],
            unit="{event}",
            description="Events saved in the outbox that are not published yet (a backlog means the broker is down)",
        )

    async def run(self, stop: asyncio.Event) -> None:
        """Publish until `stop` is set. A failed run is logged and tried again after the pause."""
        while not stop.is_set():
            try:
                full_batch = await self.publish_pending() == self._batch_size
            except Exception:
                logger.exception("publishing from the outbox failed")
                full_batch = False
            if not full_batch:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self._interval)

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
