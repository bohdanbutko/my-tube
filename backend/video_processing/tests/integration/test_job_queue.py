import json
from uuid import uuid7

import aio_pika
import pytest

from video_processing.adapters.outbound.rabbitmq.job_queue import QUEUE, RabbitMqJobQueue
from video_processing.application.errors import QueueUnavailable

pytestmark = pytest.mark.integration


async def drain(url: str) -> list[aio_pika.abc.AbstractIncomingMessage]:
    """What is in the queue now, taken out (the tests share one broker, so each test leaves it empty)."""
    connection = await aio_pika.connect(url)
    async with connection:
        channel = await connection.channel()
        queue = await channel.declare_queue(QUEUE, durable=True)
        taken = []
        while message := await queue.get(fail=False):
            await message.ack()
            taken.append(message)
        return taken


async def test_a_job_is_put_in_a_queue_that_keeps_it_and_the_message_names_the_video(rabbitmq_url: str):
    video_id = uuid7()
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        await queue.enqueue(video_id)
    finally:
        await queue.close()

    (message,) = await drain(rabbitmq_url)
    assert json.loads(message.body) == {"video_id": str(video_id)}
    assert (
        message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    )  # written to disk: survives a restart of the broker
    assert message.message_id == str(video_id)


async def test_the_queue_is_durable(rabbitmq_url: str):
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        await queue.enqueue(uuid7())
    finally:
        await queue.close()

    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        # declaring it again with other properties would fail: the properties are those of the real queue
        await channel.declare_queue(QUEUE, durable=True)
    await drain(rabbitmq_url)


async def test_several_jobs_keep_their_order(rabbitmq_url: str):
    ids = [uuid7() for _ in range(5)]
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        for video_id in ids:
            await queue.enqueue(video_id)
    finally:
        await queue.close()

    assert [json.loads(m.body)["video_id"] for m in await drain(rabbitmq_url)] == [str(i) for i in ids]


async def test_the_same_connection_serves_the_next_jobs(rabbitmq_url: str):
    queue = RabbitMqJobQueue(rabbitmq_url)
    try:
        await queue.enqueue(uuid7())
        await queue.enqueue(uuid7())
    finally:
        await queue.close()

    assert len(await drain(rabbitmq_url)) == 2


async def test_a_broker_that_is_down_is_a_queue_that_is_unavailable():
    queue = RabbitMqJobQueue("amqp://processing:processing@127.0.0.1:1/")

    with pytest.raises(QueueUnavailable):
        await queue.enqueue(uuid7())
    await queue.close()


async def test_a_broker_that_refuses_the_credentials_is_a_queue_that_is_unavailable(rabbitmq_url: str):
    queue = RabbitMqJobQueue(rabbitmq_url.replace("processing-password", "nope"))

    with pytest.raises(QueueUnavailable):
        await queue.enqueue(uuid7())
    await queue.close()
