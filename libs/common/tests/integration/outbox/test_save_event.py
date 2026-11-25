from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from mytube_common.events import EventEnvelope
from mytube_common.outbox import save_event

pytestmark = pytest.mark.integration

ENVELOPE = EventEnvelope(
    id=UUID("01a13b73-5d0d-7096-807d-23a80935003e"),
    type="UserRegistered",
    source="auth",
    time=datetime(2026, 10, 15, 12, 0, 0, 123456, tzinfo=UTC),
    key="user-1",
    payload={"user_id": "user-1", "email": "a@example.com"},
)


async def test_a_saved_event_is_a_row_with_all_its_fields_and_is_not_published(engine: AsyncEngine, outbox: Table):
    async with AsyncSession(engine) as session:
        await save_event(session, "identity-events", ENVELOPE)
        await session.commit()

    async with engine.connect() as connection:
        row = (await connection.execute(select(outbox))).mappings().one()
    assert row["id"] == ENVELOPE.id
    assert row["topic"] == "identity-events"
    assert (row["type"], row["source"], row["key"]) == ("UserRegistered", "auth", "user-1")
    assert row["time"] == ENVELOPE.time
    assert row["payload"] == ENVELOPE.payload
    assert row["published_at"] is None


async def test_the_trace_context_of_the_event_is_kept_with_it(engine: AsyncEngine, outbox: Table):
    traced = EventEnvelope(
        ENVELOPE.id,
        ENVELOPE.type,
        ENVELOPE.source,
        ENVELOPE.time,
        ENVELOPE.key,
        ENVELOPE.payload,
        traceparent="00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01",
    )
    async with AsyncSession(engine) as session:
        await save_event(session, "identity-events", traced)
        await session.commit()

    async with engine.connect() as connection:
        row = (await connection.execute(select(outbox))).mappings().one()
    assert row["traceparent"] == traced.traceparent


async def test_the_event_is_invisible_to_others_until_the_commit(engine: AsyncEngine, outbox: Table):
    async with AsyncSession(engine) as session:
        await save_event(session, "identity-events", ENVELOPE)

        async with engine.connect() as other:
            assert (await other.execute(select(outbox))).all() == []

        await session.commit()

    async with engine.connect() as other:
        assert len((await other.execute(select(outbox))).all()) == 1


async def test_a_rolled_back_transaction_leaves_no_event(engine: AsyncEngine, outbox: Table):
    async with AsyncSession(engine) as session:
        await save_event(session, "identity-events", ENVELOPE)
        await session.rollback()

    async with engine.connect() as connection:
        assert (await connection.execute(select(outbox))).all() == []
