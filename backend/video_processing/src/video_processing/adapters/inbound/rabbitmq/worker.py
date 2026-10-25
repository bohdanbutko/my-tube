import asyncio
import contextlib
import json
import logging
from collections.abc import Callable, Coroutine
from typing import Any
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractQueueIterator

from video_processing.adapters.outbound.rabbitmq.job_queue import QUEUE
from video_processing.application.process_video import Outcome

log = logging.getLogger(__name__)

CONNECT_TIMEOUT = 3  # seconds

type Process = Callable[
    [UUID, bool], Coroutine[Any, Any, Outcome]
]  # ProcessVideo: the id of the video, was it delivered before


class TranscodingWorker:
    """Takes the jobs from the queue one at a time and has them done (the inbound side of E5-S2).

    - One job at a time (prefetch 1): the broker keeps the others for the other workers.
    - A message is answered when its job is: acked when `ProcessVideo` says it is done, nacked back to the queue (after
      a short pause, so a failing job does not spin) when it says to try again. A message that dies with the worker,
      unanswered, goes back to the queue by itself, marked as delivered before: that mark is what lets the next worker
      take over a job that the dead one had begun.
    - On stop the worker takes no new job, lets the one in hand finish for `grace_seconds`, and if it does not, cancels
      it (which stops its ffmpeg and gives the job back) and puts the message back. A job is never lost.
    """

    def __init__(self, url: str, process: Process, grace_seconds: float, retry_pause: float) -> None:
        self._url = url
        self._process = process
        self._grace = grace_seconds
        self._retry_pause = retry_pause

    async def run(self, stop: asyncio.Event) -> None:
        connection = await aio_pika.connect_robust(self._url, timeout=CONNECT_TIMEOUT)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1)
            queue = await channel.declare_queue(QUEUE, durable=True)
            async with queue.iterator() as messages:
                while (message := await self._next(messages, stop)) is not None:
                    await self._handle(message, stop)

    @staticmethod
    async def _next(messages: AbstractQueueIterator, stop: asyncio.Event) -> AbstractIncomingMessage | None:
        """The next message, or None when the worker is asked to stop first."""
        coming = asyncio.ensure_future(anext(messages))
        stopping = asyncio.ensure_future(stop.wait())
        await asyncio.wait({coming, stopping}, return_when=asyncio.FIRST_COMPLETED)
        stopping.cancel()
        if not coming.done():
            coming.cancel()
            return None
        message = coming.result()
        if stop.is_set():  # a job came as the stop did: it is not begun, it goes back
            await message.nack(requeue=True)
            return None
        return message

    async def _handle(self, message: AbstractIncomingMessage, stop: asyncio.Event) -> None:
        try:
            video_id = UUID(json.loads(message.body)["video_id"])
        except ValueError, KeyError, TypeError:
            log.error("a message that is not a job was dropped: %r", message.body[:200])
            await message.reject(requeue=False)  # delivered for ever otherwise
            return
        work = asyncio.create_task(self._process(video_id, bool(message.redelivered)))
        stopping = asyncio.ensure_future(stop.wait())
        await asyncio.wait({work, stopping}, return_when=asyncio.FIRST_COMPLETED)
        stopping.cancel()
        if not work.done():  # asked to stop in the middle of the job
            await asyncio.wait({work}, timeout=self._grace)
            if not work.done():
                work.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await work
                await message.nack(requeue=True)
                return
        try:
            outcome = work.result()
        except Exception:
            log.exception("the job of the video %s failed in a way nobody expected", video_id)
            outcome = Outcome.RETRY
        if outcome == Outcome.DONE:
            await message.ack()
            return
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=self._retry_pause)
        await message.nack(requeue=True)
