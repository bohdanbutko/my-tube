import asyncio
import json
from collections.abc import Callable, Coroutine
from typing import Any
from uuid import UUID, uuid7

import aio_pika
import pytest
from rabbit import drain

from video_processing.adapters.inbound.rabbitmq.worker import TranscodingWorker
from video_processing.adapters.outbound.rabbitmq.job_queue import QUEUE, RabbitMqJobQueue
from video_processing.application.process_video import Outcome

pytestmark = pytest.mark.integration


class Process:
    """Stands for ProcessVideo: remembers what it was asked and answers as a test says."""

    def __init__(self, *outcomes: Outcome, hold: asyncio.Event | None = None) -> None:
        self.outcomes = list(outcomes)
        self.asked: list[tuple[UUID, bool]] = []
        self.entered = asyncio.Event()
        self.hold = hold
        self.cancelled = False

    async def __call__(self, video_id: UUID, redelivered: bool) -> Outcome:
        self.asked.append((video_id, redelivered))
        self.entered.set()
        if self.hold is not None:
            try:
                await self.hold.wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        return self.outcomes.pop(0) if self.outcomes else Outcome.DONE


def worker_for(
    url: str, process: Callable[[UUID, bool], Coroutine[Any, Any, Outcome]], grace: float = 5.0
) -> TranscodingWorker:
    return TranscodingWorker(url, process, grace_seconds=grace, retry_pause=0.1)


async def put_in_queue(url: str, *ids: UUID) -> None:
    queue = RabbitMqJobQueue(url)
    try:
        for video_id in ids:
            await queue.enqueue(video_id)
    finally:
        await queue.close()


async def until(condition: Callable[[], object], timeout: float = 20) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.05)


async def running(worker: TranscodingWorker):
    stop = asyncio.Event()
    return stop, asyncio.create_task(worker.run(stop))


async def test_a_job_is_taken_from_the_queue_processed_and_answered(rabbitmq_url: str):
    video_id = uuid7()
    process = Process()
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process))
    await until(lambda: process.asked)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False)]
    assert await drain(rabbitmq_url) == []  # acked: nothing is left to be delivered again


async def test_a_job_that_could_not_be_done_now_comes_back_after_a_pause_and_is_marked_as_delivered_again(
    rabbitmq_url: str,
):
    video_id = uuid7()
    process = Process(Outcome.RETRY, Outcome.DONE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process))
    await until(lambda: len(process.asked) == 2)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False), (video_id, True)]  # the second time the broker says: redelivered
    assert await drain(rabbitmq_url) == []


async def test_a_busy_worker_does_not_hoard_jobs_that_another_worker_could_do(rabbitmq_url: str):
    first, second = uuid7(), uuid7()
    busy, free = Process(hold=asyncio.Event()), Process()  # the first one never finishes its job
    await put_in_queue(rabbitmq_url, first)
    stop_busy, run_busy = await running(worker_for(rabbitmq_url, busy))
    await busy.entered.wait()
    await put_in_queue(rabbitmq_url, second)  # another job, and a second worker to do it
    stop_free, run_free = await running(worker_for(rabbitmq_url, free))

    await until(lambda: free.asked)  # it must not wait behind the busy one (prefetch 1)

    assert free.asked == [(second, False)]
    assert [video_id for video_id, _ in busy.asked] == [first]
    stop_free.set()
    stop_busy.set()
    await asyncio.wait_for(asyncio.gather(run_free, run_busy), timeout=15)
    await drain(rabbitmq_url)  # the job the busy one gave back


async def test_a_worker_that_is_stopped_while_idle_stops_at_once(rabbitmq_url: str):
    stop, run = await running(worker_for(rabbitmq_url, Process()))
    await asyncio.sleep(0.5)

    stop.set()

    await asyncio.wait_for(run, timeout=5)


async def test_a_worker_that_is_stopped_lets_the_job_in_hand_finish_if_it_does_within_the_grace_period(
    rabbitmq_url: str,
):
    video_id = uuid7()
    hold = asyncio.Event()
    process = Process(hold=hold)
    await put_in_queue(rabbitmq_url, video_id)
    stop, run = await running(worker_for(rabbitmq_url, process, grace=10))
    await process.entered.wait()

    stop.set()
    await asyncio.sleep(0.3)
    assert not run.done()  # it waits for the job
    hold.set()
    await asyncio.wait_for(run, timeout=15)

    assert not process.cancelled
    assert await drain(rabbitmq_url) == []  # the job was answered, not given back


async def test_a_worker_that_is_stopped_gives_the_job_back_to_the_queue_when_it_does_not_finish_in_time(
    rabbitmq_url: str,
):
    video_id = uuid7()
    process = Process(hold=asyncio.Event())  # never finishes
    await put_in_queue(rabbitmq_url, video_id)
    stop, run = await running(worker_for(rabbitmq_url, process, grace=0.3))
    await process.entered.wait()

    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.cancelled  # what the job was doing (ffmpeg) was stopped
    (message,) = await drain(rabbitmq_url)  # and the job is not lost
    assert json.loads(message.body)["video_id"] == str(video_id)
    assert message.redelivered


async def test_a_message_that_is_not_a_job_is_dropped_and_the_next_one_is_done(rabbitmq_url: str):
    video_id = uuid7()
    process = Process()
    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        await channel.declare_queue(QUEUE, durable=True)
        for body in (b"not json", b'{"video_id": "not-a-uuid"}', b"{}"):
            await channel.default_exchange.publish(aio_pika.Message(body), routing_key=QUEUE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process))
    await until(lambda: process.asked)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False)]
    assert await drain(rabbitmq_url) == []  # the broken ones are not delivered for ever
