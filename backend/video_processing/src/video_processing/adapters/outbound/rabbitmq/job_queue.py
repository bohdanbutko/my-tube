import asyncio
import json
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractRobustConnection
from aio_pika.exceptions import AMQPError

from video_processing.application.errors import QueueUnavailable

QUEUE = "transcoding"  # the jobs of the workers; RabbitMQ is an internal detail of this service, not a contract (0003)
CONNECT_TIMEOUT = 3  # seconds
PUBLISH_TIMEOUT = 5


class RabbitMqJobQueue:
    """The queue of the transcoding jobs. One connection is kept and used again; it comes back by itself when it drops.

    A job is a persistent message in a durable queue (it survives a restart of the broker), and `enqueue` returns only
    when the broker has confirmed that it has the message (a publisher confirm), so the caller may write that down.
    """

    def __init__(self, url: str) -> None:
        self._url = url
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None
        self._lock = asyncio.Lock()

    async def enqueue(self, video_id: UUID) -> None:
        message = aio_pika.Message(
            body=json.dumps({"video_id": str(video_id)}).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(video_id),
        )
        try:
            channel = await self._channel_of_queue()
            await channel.default_exchange.publish(message, routing_key=QUEUE, timeout=PUBLISH_TIMEOUT)
        except (OSError, AMQPError) as error:  # not reached, a wrong password, or the broker did not confirm
            raise QueueUnavailable from error

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = self._channel = None

    async def _channel_of_queue(self) -> AbstractChannel:
        async with self._lock:  # two jobs at the same moment must not open two connections
            if self._channel is None or self._channel.is_closed:
                self._connection = await aio_pika.connect_robust(self._url, timeout=CONNECT_TIMEOUT)
                self._channel = await self._connection.channel()  # with publisher confirms
                await self._channel.declare_queue(QUEUE, durable=True)
        return self._channel
