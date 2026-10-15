from typing import Protocol

from mytube_common.events import EventEnvelope


class EventBroker(Protocol):
    """Where the outbox publisher sends the events; the Kafka implementation comes with E2-S4."""

    async def publish(self, topic: str, envelope: EventEnvelope) -> None: ...
