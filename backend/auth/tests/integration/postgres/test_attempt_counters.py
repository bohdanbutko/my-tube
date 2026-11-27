import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from auth.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from auth.application.attempt_limits import AttemptLimiter
from auth.application.errors import TooManyAttempts
from auth.application.ports import Limit

pytestmark = pytest.mark.integration

LIMIT = Limit(max_attempts=3, window=timedelta(minutes=10), lockout=timedelta(minutes=20))
START = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def limiter(unit_of_work: Callable[[], PostgresUnitOfWork], clock: Clock) -> AttemptLimiter:
    return AttemptLimiter(unit_of_work, clock)


async def test_a_key_that_reaches_the_limit_is_locked_until_the_lockout_ends(limiter: AttemptLimiter, clock: Clock):
    for _ in range(LIMIT.max_attempts - 1):
        await limiter.record("key", LIMIT)
    await limiter.check("key")  # one short of the limit

    await limiter.record("key", LIMIT)

    with pytest.raises(TooManyAttempts) as refused:
        await limiter.check("key")
    assert refused.value.retry_after == LIMIT.lockout
    clock.now += LIMIT.lockout
    await limiter.check("key")


async def test_an_attempt_after_the_window_begins_the_count_again_and_clearing_forgets_it(
    limiter: AttemptLimiter, clock: Clock
):
    for _ in range(LIMIT.max_attempts - 1):
        await limiter.record("key", LIMIT)
    clock.now += LIMIT.window
    for _ in range(LIMIT.max_attempts - 1):
        await limiter.record("key", LIMIT)
    await limiter.check("key")  # the first two were forgotten

    await limiter.clear("key")
    await limiter.record("key", LIMIT)
    await limiter.check("key")


async def test_attempts_at_the_same_moment_are_all_counted(limiter: AttemptLimiter):
    await asyncio.gather(*(limiter.record("key", LIMIT) for _ in range(LIMIT.max_attempts)))

    with pytest.raises(TooManyAttempts):
        await limiter.check("key")


async def test_the_finished_counters_are_deleted_and_the_open_ones_are_not(
    unit_of_work: Callable[[], PostgresUnitOfWork], limiter: AttemptLimiter, clock: Clock
):
    await limiter.record("finished", LIMIT)
    for _ in range(LIMIT.max_attempts):
        await limiter.record("locked", LIMIT)
    clock.now += LIMIT.window + timedelta(minutes=1)
    await limiter.record("recent", LIMIT)

    async with unit_of_work() as work:
        deleted = await work.attempts.delete_finished(clock.now - LIMIT.window, clock.now)
        await work.commit()

    assert deleted == 1
    async with unit_of_work() as work:
        assert await work.attempts.locked_until("locked") is not None
        assert await work.attempts.locked_until("finished") is None
