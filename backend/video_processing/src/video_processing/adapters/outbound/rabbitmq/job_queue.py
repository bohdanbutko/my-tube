import asyncio
import json
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractRobustConnection
from aio_pika.exceptions import AMQPError
from mytube_common.tracing import current_traceparent
from opentelemetry import trace
from opentelemetry.trace import SpanKind, TracerProvider

from video_processing.adapters.outbound.rabbitmq.topology import QUEUE, declare_queues
from video_processing.application.errors import QueueUnavailable

CONNECT_TIMEOUT = 3  # seconds
PUBLISH_TIMEOUT = 5


class RabbitMqJobQueue:
    """The queue of the transcoding jobs. One connection is kept and used again; it comes back by itself when it drops.

    A job is a persistent message in a durable queue (it survives a restart of the broker), and `enqueue` returns only
    when the broker has confirmed that it has the message (a publisher confirm), so the caller may write that down.
    """

    def __init__(self, url: str, tracer_provider: TracerProvider | None = None) -> None:
        self._tracer = (tracer_provider or trace.get_tracer_provider()).get_tracer("video_processing")
        self._url = url
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None
        self._lock = asyncio.Lock()

    async def enqueue(self, video_id: UUID) -> None:
        """Puts the job in the queue, inside a span, and passes the trace on in a header, so the worker continues it."""
        attributes = {"messaging.system": "rabbitmq", "messaging.destination.name": QUEUE}
        with self._tracer.start_as_current_span("transcoding publish", kind=SpanKind.PRODUCER, attributes=attributes):
            traceparent = current_traceparent()
            message = aio_pika.Message(
                body=json.dumps({"video_id": str(video_id)}).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=str(video_id),
                headers={"traceparent": traceparent} if traceparent else None,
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
                await declare_queues(self._channel)
        return self._channel
