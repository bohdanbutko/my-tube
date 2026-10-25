import asyncio
import contextlib
import json
import logging
from collections.abc import Callable, Coroutine
from typing import Any
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage, AbstractQueueIterator
from aio_pika.exceptions import AMQPError
from pamqp.commands import Basic

from video_processing.adapters.outbound.rabbitmq.job_queue import CONNECT_TIMEOUT
from video_processing.adapters.outbound.rabbitmq.topology import RETRY_QUEUE, declare_queues
from video_processing.application.process_video import Outcome

log = logging.getLogger(__name__)

type Process = Callable[[UUID, bool], Coroutine[Any, Any, Outcome]]  # ProcessVideo: (video_id, redelivered)


class TranscodingWorker:
    """Takes the jobs from the queue one at a time and has them done (the inbound side of E5-S2).

    A message is answered when its job is, as `ProcessVideo` says: acked when it is done, moved to the retry queue when
    an attempt failed, rejected into the dead letter queue when the job failed for good (0037). A message that dies with
    the worker, unanswered, goes back to the queue by itself marked as delivered before; that mark lets the next worker
    take over the job the dead one had begun.

    On stop the worker takes no new job, lets the one in hand go on for `grace_seconds`, and then cancels it (which
    stops its ffmpeg and gives the job back) and puts the message back.
    """

    def __init__(self, url: str, process: Process, grace_seconds: float, retry_delay: float) -> None:
        self._url = url
        self._process = process
        self._grace = grace_seconds
        self._retry_delay = retry_delay

    async def run(self, stop: asyncio.Event) -> None:
        connection = await aio_pika.connect_robust(self._url, timeout=CONNECT_TIMEOUT)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1)  # one job at a time; the broker keeps the rest for others
            queue = await declare_queues(channel)
            async with queue.iterator() as messages:
                while (message := await self._next(messages, stop)) is not None:
                    await self._handle(channel, message, stop)

    @staticmethod
    async def _next(messages: AbstractQueueIterator, stop: asyncio.Event) -> AbstractIncomingMessage | None:
        """The next message, or None when the worker is asked to stop first."""
        coming = asyncio.ensure_future(anext(messages))
        if not await _finished_before_stop(coming, stop):
            coming.cancel()
            return None
        message = coming.result()
        if stop.is_set():  # a job came as the stop did: it is not begun, it goes back
            await message.nack(requeue=True)
            return None
        return message

    async def _handle(self, channel: AbstractChannel, message: AbstractIncomingMessage, stop: asyncio.Event) -> None:
        try:
            video_id = UUID(json.loads(message.body)["video_id"])
        except ValueError, KeyError, TypeError:
            log.error("a message that is not a job was dropped: %r", message.body[:200])
            await message.reject(requeue=False)  # delivered for ever otherwise
            return
        match await self._process_until_stop(video_id, bool(message.redelivered), stop):
            case Outcome.DONE:
                await message.ack()
            case Outcome.RETRY:
                await self._delay(channel, message)
            case Outcome.DEAD:
                await message.reject(requeue=False)  # the dead letter exchange of the queue moves it
            case Outcome.REQUEUE | None:  # None: the stop cut the job short
                await message.nack(requeue=True)

    async def _delay(self, channel: AbstractChannel, message: AbstractIncomingMessage) -> None:
        """Puts the job in the retry queue (it comes back to the work queue when its delay is over) and answers."""
        retry = aio_pika.Message(
            body=message.body,
            content_type=message.content_type,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=message.message_id,
            expiration=self._retry_delay,
        )
        try:
            confirmation = await channel.default_exchange.publish(retry, routing_key=RETRY_QUEUE, mandatory=True)
        except AMQPError, OSError:
            log.exception("the job could not be put in the retry queue; it goes back to the queue at once")
            await message.nack(requeue=True)
            return
        if not isinstance(confirmation, Basic.Ack):  # a message that no queue took comes back as a return
            log.error("the retry queue did not take the job; it goes back to the queue at once")
            await message.nack(requeue=True)
            return
        await message.ack()

    async def _process_until_stop(self, video_id: UUID, redelivered: bool, stop: asyncio.Event) -> Outcome | None:
        """The outcome of the job, or None when the stop cut it short (it was cancelled and gave itself back)."""
        work = asyncio.create_task(self._process(video_id, redelivered))
        if not await _finished_before_stop(work, stop):
            await asyncio.wait({work}, timeout=self._grace)
            if not work.done():
                work.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await work
                return None
        try:
            return work.result()
        except Exception:
            log.exception("the job of the video %s failed in a way nobody expected", video_id)
            return Outcome.REQUEUE  # its state is not known: only a redelivered message lets a worker take it over


async def _finished_before_stop(task: asyncio.Future, stop: asyncio.Event) -> bool:
    stopping = asyncio.ensure_future(stop.wait())
    await asyncio.wait({task, stopping}, return_when=asyncio.FIRST_COMPLETED)
    stopping.cancel()
    return task.done()
