import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from confluent_kafka import Message, Producer
from sqlalchemy.exc import InterfaceError, OperationalError

from mytube_common.kafka.broker import produce_and_wait
from mytube_common.kafka.security import client_config

log = logging.getLogger(__name__)

DEAD_LETTER_SUFFIX = ".dlq"
MAX_ERROR_LENGTH = 1000

# What an outage looks like from a handler: a connection that cannot be made or was lost, a timeout. Such an error says
# nothing about the event, so the event is not a poison (it is delivered again when the service is back).
OUTAGE_ERRORS: tuple[type[BaseException], ...] = (OSError, OperationalError, InterfaceError)


# The consumer sleeps between the attempts without polling, and a broker throws a consumer that does not poll for
# `max.poll.interval.ms` (five minutes) out of its group: the pauses of one event must stay well under that.
MAX_TOTAL_PAUSE = 120.0  # seconds


@dataclass(frozen=True)
class RetryPolicy:
    """What a consumer does with an event whose handler fails (E2-S8).

    The handler is tried again up to `max_attempts` times in all, waiting `delay` seconds after the first failure,
    twice as long after the second, and so on. An event that still fails goes to the dead-letter topic of its topic
    (`<topic>.dlq`), and the consumer goes on with the next one. A message that cannot be read at all (no valid
    envelope, not Avro) is not tried again: it goes there at once.

    An outage is not a poison: an error that is one of `transient` or of `OUTAGE_ERRORS` is raised and stops the
    consumer as it always did (the supervisor starts it again and the event is delivered again), so that a database
    that is down for a minute does not empty the topic into the dead-letter topic.
    """

    max_attempts: int = 3
    delay: float = 1.0
    transient: tuple[type[BaseException], ...] = ()

    def __post_init__(self) -> None:
        if self.max_attempts < 1 or self.delay < 0:
            raise ValueError("RetryPolicy needs at least one attempt and a delay that is not negative")
        if self.total_pause > MAX_TOTAL_PAUSE:
            raise ValueError(
                f"RetryPolicy would sleep {self.total_pause:g} s between the attempts of one event; "
                f"the most is {MAX_TOTAL_PAUSE:g} s (the consumer does not poll while it sleeps)"
            )

    @property
    def total_pause(self) -> float:
        """The seconds a consumer sleeps in all between the attempts of one event that keeps failing."""
        return self.delay * (2 ** (self.max_attempts - 1) - 1)

    def is_transient(self, error: BaseException) -> bool:
        return isinstance(error, (*OUTAGE_ERRORS, *self.transient))


def header_bytes(message: Message) -> dict[str, bytes]:
    """The headers of a message as bytes (the type of the library allows text too)."""
    return {
        name: value if isinstance(value, bytes) else value.encode()
        for name, value in message.headers() or []
        if value is not None
    }


class DeadLetters:
    """Keeps the messages a consumer gave up on, as they came, with what is needed to understand and resend them."""

    def __init__(self, bootstrap_servers: str, group_id: str) -> None:
        self._producer = Producer(client_config(bootstrap_servers, {"enable.idempotence": True}))
        self._group_id = group_id

    async def send(self, message: Message, error: BaseException, attempts: int) -> None:
        topic = message.topic() or ""
        description = f"{type(error).__name__}: {error}"[:MAX_ERROR_LENGTH]
        details = {
            "dlq_error": description,
            "dlq_attempts": str(attempts),
            "dlq_source_topic": topic,
            "dlq_source_partition": str(message.partition()),
            "dlq_source_offset": str(message.offset()),
            "dlq_consumer_group": self._group_id,
            "dlq_time": datetime.now(UTC).isoformat(),
        }
        await produce_and_wait(
            self._producer,
            f"{topic}{DEAD_LETTER_SUFFIX}",
            "the dead letter",
            value=message.value(),
            key=message.key(),
            headers=[*header_bytes(message).items(), *((name, value.encode()) for name, value in details.items())],
        )
        log.warning(
            "an event was sent to the dead-letter topic",
            extra={"topic": topic, "offset": message.offset(), "attempts": attempts, "error": description},
        )
