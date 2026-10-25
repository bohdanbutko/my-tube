import aio_pika

from video_processing.adapters.outbound.rabbitmq.job_queue import QUEUE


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
