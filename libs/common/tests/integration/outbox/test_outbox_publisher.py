import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid7

import pytest
from metrics_support import meters, points
from sqlalchemy import Table, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from mytube_common.events import EventEnvelope
from mytube_common.outbox import OutboxPublisher, save_event

pytestmark = pytest.mark.integration

START = datetime(2026, 10, 15, 12, 0, 0, tzinfo=UTC)


class BrokerDown(Exception):
    pass


class FakeBroker:
    def __init__(self) -> None:
        self.published: list[tuple[str, EventEnvelope]] = []
        self.fail_at: int | None = None  # the number of events published so far at which publishing fails

    async def publish(self, topic: str, envelope: EventEnvelope) -> None:
        if len(self.published) == self.fail_at:
            raise BrokerDown
        self.published.append((topic, envelope))


class CancelledAfterPublish(FakeBroker):
    """Sends the event and then the process is stopped, before the publisher could mark the event as published."""

    async def publish(self, topic: str, envelope: EventEnvelope) -> None:
        await super().publish(topic, envelope)
        raise asyncio.CancelledError


class GatedBroker(FakeBroker):
    """Holds the publisher inside its transaction until the test lets it go."""

    def __init__(self) -> None:
        super().__init__()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def publish(self, topic: str, envelope: EventEnvelope) -> None:
        self.entered.set()
        await self.release.wait()
        await super().publish(topic, envelope)


def event(number: int) -> EventEnvelope:
    return EventEnvelope(
        id=uuid7(),
        type="UserRegistered",
        source="auth",
        time=START + timedelta(seconds=number),
        key=f"user-{number}",
        payload={"user_id": f"user-{number}"},
    )


async def save(engine: AsyncEngine, *envelopes: EventEnvelope, topic: str = "identity-events") -> None:
    async with AsyncSession(engine) as session:
        for envelope in envelopes:
            await save_event(session, topic, envelope)
        await session.commit()


def publisher(
    engine: AsyncEngine, broker: FakeBroker, batch_size: int = 100, interval: float = 0.05
) -> OutboxPublisher:
    return OutboxPublisher(async_sessionmaker(engine), broker, batch_size=batch_size, interval=interval)


async def until(condition: Callable[[], bool], timeout: float = 3) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


async def published_flags(engine: AsyncEngine, outbox: Table) -> list[bool]:
    async with engine.connect() as connection:
        rows = await connection.execute(select(outbox.c.published_at).order_by(outbox.c.seq))
    return [published_at is not None for (published_at,) in rows]


async def test_the_events_are_published_in_the_order_they_were_saved_and_marked_published(
    engine: AsyncEngine, outbox: Table
):
    first, second, third = event(1), event(2), event(3)
    await save(engine, first, second)
    await save(engine, third, topic="other-events")
    broker = FakeBroker()

    count = await publisher(engine, broker).publish_pending()

    assert count == 3
    assert broker.published == [("identity-events", first), ("identity-events", second), ("other-events", third)]
    assert await published_flags(engine, outbox) == [True, True, True]


async def test_the_trace_context_saved_with_the_event_goes_to_the_broker(engine: AsyncEngine):
    traced = EventEnvelope(
        id=uuid7(),
        type="UserRegistered",
        source="auth",
        time=START,
        key="user-1",
        payload={"user_id": "user-1"},
        traceparent="00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01",
    )
    await save(engine, traced)
    broker = FakeBroker()

    await publisher(engine, broker).publish_pending()

    [(_, published)] = broker.published
    assert published.traceparent == traced.traceparent


async def test_published_events_are_not_published_again(engine: AsyncEngine):
    await save(engine, event(1), event(2))
    broker = FakeBroker()
    outbox_publisher = publisher(engine, broker)
    await outbox_publisher.publish_pending()

    count = await outbox_publisher.publish_pending()

    assert count == 0
    assert len(broker.published) == 2


async def test_one_run_publishes_no_more_than_the_batch_size(engine: AsyncEngine):
    events = [event(number) for number in range(1, 4)]
    await save(engine, *events)
    broker = FakeBroker()
    outbox_publisher = publisher(engine, broker, batch_size=2)

    assert await outbox_publisher.publish_pending() == 2
    assert [envelope for _, envelope in broker.published] == events[:2]

    assert await outbox_publisher.publish_pending() == 1
    assert [envelope for _, envelope in broker.published] == events


async def test_a_failure_stops_the_run_and_keeps_what_was_published_before_it(engine: AsyncEngine, outbox: Table):
    events = [event(number) for number in range(1, 4)]
    await save(engine, *events)
    broker = FakeBroker()
    broker.fail_at = 1
    outbox_publisher = publisher(engine, broker)

    with pytest.raises(BrokerDown):
        await outbox_publisher.publish_pending()

    assert [envelope for _, envelope in broker.published] == events[:1]
    assert await published_flags(engine, outbox) == [True, False, False]

    broker.fail_at = None
    assert await outbox_publisher.publish_pending() == 2
    assert [envelope for _, envelope in broker.published] == events


async def test_an_event_sent_before_the_publisher_stopped_is_published_again(engine: AsyncEngine, outbox: Table):
    # The case we really want to cover is a crash between "the broker accepted the event" and "the event is marked
    # published". A real crash cannot be staged inside a test, so we stand in for it: the broker takes the event and
    # then the task is cancelled. CancelledError is not an Exception, so the transaction is rolled back and the event
    # stays unmarked, exactly as it would after a crash. The next run must send it again (at-least-once, 0030).
    first = event(1)
    await save(engine, first)
    broker = CancelledAfterPublish()

    with pytest.raises(asyncio.CancelledError):
        await publisher(engine, broker).publish_pending()

    assert await published_flags(engine, outbox) == [False]

    restarted = FakeBroker()
    assert await publisher(engine, restarted).publish_pending() == 1
    assert restarted.published == [("identity-events", first)]
    assert await published_flags(engine, outbox) == [True]


async def test_a_second_publisher_does_not_wait_for_the_first_and_takes_other_events(engine: AsyncEngine):
    events = [event(number) for number in range(1, 5)]
    await save(engine, *events)
    first_broker, second_broker = GatedBroker(), FakeBroker()
    first = asyncio.create_task(publisher(engine, first_broker, batch_size=2).publish_pending())
    await first_broker.entered.wait()  # the first publisher now holds its events locked

    try:
        # With a plain FOR UPDATE the second publisher would wait here for the first one; SKIP LOCKED lets it pass.
        second_count = await asyncio.wait_for(
            publisher(engine, second_broker, batch_size=2).publish_pending(), timeout=3
        )
    finally:
        first_broker.release.set()
        await first
    assert second_count == 2
    assert [envelope for _, envelope in second_broker.published] == events[2:]
    assert [envelope for _, envelope in first_broker.published] == events[:2]


async def test_run_publishes_the_backlog_without_pausing_and_stops_when_asked_even_during_the_pause(
    engine: AsyncEngine,
):
    events = [event(number) for number in range(1, 4)]
    await save(engine, *events)
    broker, stop = FakeBroker(), asyncio.Event()
    # a pause of a minute and a batch of one: the backlog must not wait for the pause
    running = asyncio.create_task(publisher(engine, broker, batch_size=1, interval=60).run(stop))

    await until(lambda: len(broker.published) == 3)
    stop.set()
    await asyncio.wait_for(running, timeout=3)

    assert [envelope for _, envelope in broker.published] == events


async def test_run_publishes_events_that_are_saved_while_it_runs(engine: AsyncEngine):
    broker, stop = FakeBroker(), asyncio.Event()
    running = asyncio.create_task(publisher(engine, broker).run(stop))
    later = event(1)

    await save(engine, later)
    await until(lambda: len(broker.published) == 1)
    stop.set()
    await asyncio.wait_for(running, timeout=3)

    assert broker.published == [("identity-events", later)]


async def test_run_goes_on_after_the_broker_failed(engine: AsyncEngine):
    first = event(1)
    await save(engine, first)
    broker, stop = FakeBroker(), asyncio.Event()
    broker.fail_at = 0
    running = asyncio.create_task(publisher(engine, broker).run(stop))

    await asyncio.sleep(0.2)  # several failed runs
    broker.fail_at = None
    await until(lambda: len(broker.published) == 1)
    stop.set()
    await asyncio.wait_for(running, timeout=3)

    assert broker.published == [("identity-events", first)]


async def test_the_number_of_events_waiting_is_measured_after_every_run(engine: AsyncEngine):
    provider, reader = meters()
    await save(engine, event(1), event(2), event(3))
    broker = FakeBroker()
    broker.fail_at = 1  # the first is published, the run stops at the second
    outbox_publisher = OutboxPublisher(async_sessionmaker(engine), broker, interval=0.05, meter_provider=provider)

    with pytest.raises(BrokerDown):
        await outbox_publisher.publish_pending()
    assert points(reader, "mytube.outbox.unpublished") == [({}, 2)]

    broker.fail_at = None
    await outbox_publisher.publish_pending()
    assert points(reader, "mytube.outbox.unpublished") == [({}, 0)]


class Clock:
    """The seconds of a clock the test moves by hand."""

    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


async def test_the_wait_of_the_oldest_event_grows_with_the_clock_until_it_is_published(engine: AsyncEngine):
    provider, reader = meters()
    clock = Clock(START.timestamp() + 100)
    await save(engine, event(1), event(3))  # made 99 and 97 seconds ago
    broker = FakeBroker()
    broker.fail_at = 0
    outbox_publisher = OutboxPublisher(async_sessionmaker(engine), broker, meter_provider=provider, clock=clock)

    with pytest.raises(BrokerDown):
        await outbox_publisher.publish_pending()
    assert points(reader, "mytube.outbox.oldest_unpublished_age") == [({}, 99)]
    clock.now += 60  # the publisher is stuck: nobody measures again, but the wait goes on
    assert points(reader, "mytube.outbox.oldest_unpublished_age") == [({}, 159)]

    broker.fail_at = None
    await outbox_publisher.publish_pending()
    assert points(reader, "mytube.outbox.oldest_unpublished_age") == [({}, 0)]


async def test_the_time_since_the_last_run_shows_a_loop_that_stopped_going_round(engine: AsyncEngine):
    provider, reader = meters()
    clock = Clock(1000)
    broker, stop = FakeBroker(), asyncio.Event()
    outbox_publisher = OutboxPublisher(
        async_sessionmaker(engine), broker, interval=0.01, meter_provider=provider, clock=clock
    )
    running = asyncio.create_task(outbox_publisher.run(stop))

    await asyncio.sleep(0.1)  # runs at the second 1000 of the clock
    clock.now += 30
    await asyncio.sleep(0.1)  # runs at the second 1030
    stop.set()
    await asyncio.wait_for(running, timeout=3)
    assert points(reader, "mytube.outbox.last_run_age") == [({}, 0)]
    clock.now += 45  # the loop is not going round any more

    assert points(reader, "mytube.outbox.last_run_age") == [({}, 45)]


async def test_every_run_touches_the_file_a_liveness_probe_looks_at(engine: AsyncEngine, tmp_path: Path):
    alive = tmp_path / "alive"
    broker, stop = FakeBroker(), asyncio.Event()
    outbox_publisher = OutboxPublisher(async_sessionmaker(engine), broker, interval=0.01, heartbeat_file=alive)
    running = asyncio.create_task(outbox_publisher.run(stop))

    await until(alive.exists)
    first = alive.stat().st_mtime_ns
    await until(lambda: alive.stat().st_mtime_ns != first)
    stop.set()
    await asyncio.wait_for(running, timeout=3)


async def age_published(engine: AsyncEngine, outbox: Table, *numbers: int, days: int) -> None:
    """Makes the events of these keys (`user-N`) published `days` ago."""
    async with engine.begin() as connection:
        keys = [f"user-{number}" for number in numbers]
        await connection.execute(
            update(outbox).where(outbox.c.key.in_(keys)).values(published_at=func.now() - timedelta(days=days))
        )


async def keys_left(engine: AsyncEngine, outbox: Table) -> list[str]:
    async with engine.connect() as connection:
        return [key for (key,) in await connection.execute(select(outbox.c.key).order_by(outbox.c.seq))]


async def test_published_events_older_than_the_retention_are_deleted_and_nothing_else(
    engine: AsyncEngine, outbox: Table
):
    await save(engine, event(1), event(2), event(3))
    broker = FakeBroker()
    broker.fail_at = 3
    outbox_publisher = OutboxPublisher(async_sessionmaker(engine), broker, retention=timedelta(days=7))
    await outbox_publisher.publish_pending()
    await save(engine, event(4))  # not published yet
    await age_published(engine, outbox, 1, 2, days=10)  # old; the third one was published a moment ago

    deleted = await outbox_publisher.purge_published()

    assert deleted == 2
    assert await keys_left(engine, outbox) == ["user-3", "user-4"]  # the recent one, and the one nobody has published


async def test_the_run_deletes_old_published_events_by_itself(engine: AsyncEngine, outbox: Table):
    await save(engine, event(1), event(2))
    broker = FakeBroker()
    outbox_publisher = OutboxPublisher(
        async_sessionmaker(engine), broker, interval=0.05, retention=timedelta(days=7), purge_interval=0.05
    )
    await outbox_publisher.publish_pending()
    await age_published(engine, outbox, 1, days=10)
    stop = asyncio.Event()
    running = asyncio.create_task(outbox_publisher.run(stop))

    async with asyncio.timeout(3):
        while await keys_left(engine, outbox) != ["user-2"]:
            await asyncio.sleep(0.02)
    stop.set()
    await asyncio.wait_for(running, timeout=3)


async def test_without_a_retention_nothing_is_deleted(engine: AsyncEngine, outbox: Table):
    await save(engine, event(1))
    outbox_publisher = OutboxPublisher(async_sessionmaker(engine), FakeBroker(), retention=None)
    await outbox_publisher.publish_pending()
    await age_published(engine, outbox, 1, days=1000)

    assert await outbox_publisher.purge_published() == 0
    assert await keys_left(engine, outbox) == ["user-1"]
