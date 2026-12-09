import asyncio
import json
import time
from collections.abc import Callable, Coroutine
from typing import Any
from uuid import UUID, uuid7

import aio_pika
import pytest
from rabbit import drain

from video_processing.adapters.inbound.rabbitmq.worker import TranscodingWorker
from video_processing.adapters.outbound.rabbitmq.job_queue import RabbitMqJobQueue
from video_processing.adapters.outbound.rabbitmq.topology import DEAD_LETTER_QUEUE, QUEUE, RETRY_QUEUE, declare_queues
from video_processing.application.process_video import Outcome

pytestmark = pytest.mark.integration


class Process:
    """Stands for ProcessVideo: remembers what it was asked and answers as a test says."""

    def __init__(self, *outcomes: Outcome | Exception, hold: asyncio.Event | None = None) -> None:
        self.outcomes = list(outcomes)
        self.asked: list[tuple[UUID, bool]] = []
        self.times: list[float] = []
        self.entered = asyncio.Event()
        self.hold = hold
        self.cancelled = False

    async def __call__(self, video_id: UUID, redelivered: bool) -> Outcome:
        self.asked.append((video_id, redelivered))
        self.times.append(time.monotonic())
        self.entered.set()
        if self.hold is not None:
            try:
                await self.hold.wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        outcome = self.outcomes.pop(0) if self.outcomes else Outcome.DONE
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def worker_for(
    url: str,
    process: Callable[[UUID, bool], Coroutine[Any, Any, Outcome]],
    grace: float = 5.0,
    retry_delay: float = 0.1,
    requeue_pause: float = 0.05,
) -> TranscodingWorker:
    return TranscodingWorker(url, process, grace_seconds=grace, retry_delay=retry_delay, requeue_pause=requeue_pause)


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


async def test_a_job_that_could_not_be_done_now_comes_back_once_the_retry_delay_is_over(rabbitmq_url: str):
    video_id = uuid7()
    process = Process(Outcome.RETRY, Outcome.DONE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process, retry_delay=1))
    await until(lambda: len(process.asked) == 2)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False), (video_id, False)]  # a new delivery: nobody died with the first
    assert process.times[1] - process.times[0] >= 0.9
    assert await drain(rabbitmq_url) == []


async def test_a_worker_that_waits_for_a_retry_takes_the_next_job_meanwhile(rabbitmq_url: str):
    first, second = uuid7(), uuid7()
    process = Process(Outcome.RETRY)
    await put_in_queue(rabbitmq_url, first, second)

    stop, run = await running(worker_for(rabbitmq_url, process, retry_delay=5))
    await until(lambda: len(process.asked) == 2)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert [video_id for video_id, _ in process.asked] == [first, second]  # no sleeping in the worker
    await drain(rabbitmq_url, RETRY_QUEUE)


async def test_a_job_that_is_over_for_good_goes_to_the_dead_letter_queue(rabbitmq_url: str):
    video_id = uuid7()
    process = Process(Outcome.DEAD)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process))
    await until(lambda: process.asked)
    await asyncio.sleep(0.5)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert [json.loads(m.body)["video_id"] for m in await drain(rabbitmq_url, DEAD_LETTER_QUEUE)] == [str(video_id)]
    assert await drain(rabbitmq_url) == []


async def test_when_the_retry_queue_does_not_take_the_job_it_goes_back_to_the_work_queue_at_once(rabbitmq_url: str):
    video_id = uuid7()
    process = Process(Outcome.RETRY, Outcome.DONE)
    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        stop, run = await running(worker_for(rabbitmq_url, process, retry_delay=30))
        await asyncio.sleep(0.5)  # the worker has declared the queues
        channel = await connection.channel()
        await (await channel.get_queue(RETRY_QUEUE)).delete()  # a publish to it finds no queue
        body = json.dumps({"video_id": str(video_id)}).encode()  # not by RabbitMqJobQueue: it declares the queues again
        await channel.default_exchange.publish(aio_pika.Message(body), routing_key=QUEUE)
        await until(lambda: len(process.asked) == 2)  # not after 30 seconds
        stop.set()
        await asyncio.wait_for(run, timeout=15)

    assert process.asked[1] == (video_id, True)


async def test_a_job_that_blew_up_in_a_way_nobody_expected_comes_back_as_redelivered_after_a_pause(rabbitmq_url: str):
    """Its state is not known (it may be in process), so the message must be the one that lets a worker take it over.
    The pause is for a database that is down: without it the same job would be tried again and again at once."""
    video_id = uuid7()
    process = Process(RuntimeError("nobody expected this"), Outcome.DONE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process, retry_delay=30, requeue_pause=1))
    await until(lambda: len(process.asked) == 2)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False), (video_id, True)]
    assert process.times[1] - process.times[0] >= 0.9
    assert await drain(rabbitmq_url) == []


async def test_a_worker_that_is_stopped_does_not_wait_out_the_pause_before_it_gives_the_job_back(rabbitmq_url: str):
    video_id = uuid7()
    process = Process(RuntimeError("nobody expected this"), Outcome.DONE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process, requeue_pause=60))
    await until(lambda: process.asked)
    await asyncio.sleep(0.2)  # the job blew up and the worker is in its pause
    stop.set()
    await asyncio.wait_for(run, timeout=5)  # not after 60 seconds

    assert len(process.asked) == 1
    assert [message.redelivered for message in await drain(rabbitmq_url)] == [True]  # the job is not lost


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


async def test_a_message_that_is_not_a_job_goes_to_the_dead_letter_queue_and_the_next_one_is_done(rabbitmq_url: str):
    video_id = uuid7()
    process = Process()
    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        await declare_queues(channel)
        for body in (b"not json", b'{"video_id": "not-a-uuid"}', b"{}"):
            await channel.default_exchange.publish(aio_pika.Message(body), routing_key=QUEUE)
    await put_in_queue(rabbitmq_url, video_id)

    stop, run = await running(worker_for(rabbitmq_url, process))
    await until(lambda: process.asked)
    stop.set()
    await asyncio.wait_for(run, timeout=15)

    assert process.asked == [(video_id, False)]
    assert await drain(rabbitmq_url) == []  # the broken ones are not delivered for ever
    assert len(await drain(rabbitmq_url, DEAD_LETTER_QUEUE)) == 3  # but kept, for someone to look at
