import aio_pika

from video_processing.adapters.outbound.rabbitmq.job_queue import CONNECT_TIMEOUT


async def broker_is_up(url: str) -> bool:
    """True when the broker accepts a connection with the credentials of the service (and lets it close again)."""
    try:
        connection = await aio_pika.connect(url, timeout=CONNECT_TIMEOUT)
    except OSError:  # a refused or timed-out connection, a wrong password, a server that is no broker: all are OSError
        return False
    await connection.close()
    return True
