from typing import Protocol

from mytube_common.events import EventEnvelope


class EventBroker(Protocol):
    """Where the outbox publisher sends the events (`KafkaEventBroker` in production)."""

    async def publish(self, topic: str, envelope: EventEnvelope) -> None: ...
