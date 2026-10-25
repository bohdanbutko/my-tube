from aio_pika.abc import AbstractChannel, AbstractQueue
from pamqp.common import Arguments

QUEUE = "transcoding"  # the jobs of the workers; RabbitMQ is an internal detail of this service, not a contract (0003)
RETRY_QUEUE = "transcoding.retry"
DEAD_LETTER_QUEUE = "transcoding.dlq"


def _dead_letters_to(queue: str) -> Arguments:
    return {"x-dead-letter-exchange": "", "x-dead-letter-routing-key": queue}  # "" is the default exchange


async def declare_queues(channel: AbstractChannel) -> AbstractQueue:
    """Declares the three queues and returns the work queue (0037).

    Every process that uses them declares them with these arguments, as RabbitMQ refuses a declaration that differs.
    A job rejected without requeue goes to the dead letter queue; a job that waited in the retry queue (the delay is the
    expiration of its message) goes back to the work queue.
    """
    await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True)
    await channel.declare_queue(RETRY_QUEUE, durable=True, arguments=_dead_letters_to(QUEUE))
    return await channel.declare_queue(QUEUE, durable=True, arguments=_dead_letters_to(DEAD_LETTER_QUEUE))
