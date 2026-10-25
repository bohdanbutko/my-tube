import asyncio
from uuid import uuid7

import aio_pika
import pytest
from rabbit import drain

from video_processing.adapters.outbound.rabbitmq.topology import (
    DEAD_LETTER_QUEUE,
    QUEUE,
    RETRY_QUEUE,
    declare_queues,
)

pytestmark = pytest.mark.integration


async def with_channel(url: str):
    connection = await aio_pika.connect(url)
    channel = await connection.channel()
    await declare_queues(channel)
    return connection, channel


async def test_a_job_that_is_rejected_without_requeue_lands_in_the_dead_letter_queue(rabbitmq_url: str):
    connection, channel = await with_channel(rabbitmq_url)
    async with connection:
        await channel.default_exchange.publish(aio_pika.Message(b"dead"), routing_key=QUEUE)
        queue = await channel.get_queue(QUEUE)
        message = await queue.get(timeout=5)
        await message.reject(requeue=False)
        await asyncio.sleep(0.3)

    assert [m.body for m in await drain(rabbitmq_url, DEAD_LETTER_QUEUE)] == [b"dead"]
    assert await drain(rabbitmq_url) == []


async def test_a_job_in_the_retry_queue_returns_to_the_work_queue_when_its_delay_is_over(rabbitmq_url: str):
    video_id = str(uuid7()).encode()
    connection, channel = await with_channel(rabbitmq_url)
    async with connection:
        message = aio_pika.Message(video_id, expiration=0.5)
        await channel.default_exchange.publish(message, routing_key=RETRY_QUEUE)

        assert await drain(rabbitmq_url) == []  # not yet
        await asyncio.sleep(1)

    assert [m.body for m in await drain(rabbitmq_url)] == [video_id]
