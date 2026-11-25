from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from mytube_common.events import EventEnvelope
from mytube_common.outbox.table import OUTBOX


async def save_event(session: AsyncSession, topic: str, envelope: EventEnvelope) -> None:
    """Add the event to the caller's transaction. The caller commits it together with its own data."""
    await session.execute(
        insert(OUTBOX).values(
            id=envelope.id,
            topic=topic,
            type=envelope.type,
            source=envelope.source,
            key=envelope.key,
            time=envelope.time,
            payload=dict(envelope.payload),
            traceparent=envelope.traceparent,
        )
    )
