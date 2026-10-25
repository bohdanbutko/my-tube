import aio_pika

from video_processing.adapters.outbound.rabbitmq.topology import QUEUE, declare_queues


async def drain(url: str, queue_name: str = QUEUE) -> list[aio_pika.abc.AbstractIncomingMessage]:
    """What is in a queue now, taken out (the tests share one broker, so each test leaves it empty)."""
    connection = await aio_pika.connect(url)
    async with connection:
        channel = await connection.channel()
        await declare_queues(channel)
        queue = await channel.get_queue(queue_name, ensure=True)
        taken = []
        while message := await queue.get(fail=False):
            await message.ack()
            taken.append(message)
        return taken
