from sqlalchemy import BigInteger, Column, DateTime, Identity, Index, MetaData, Table, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB


def outbox_table(metadata: MetaData) -> Table:
    """The outbox table of a service. The service's own Alembic creates it (0029)."""
    return Table(
        "outbox",
        metadata,
        Column("seq", BigInteger, Identity(), primary_key=True),
        Column("id", Uuid, nullable=False, unique=True),
        Column("topic", Text, nullable=False),
        Column("type", Text, nullable=False),
        Column("source", Text, nullable=False),
        Column("key", Text, nullable=False),
        Column("time", DateTime(timezone=True), nullable=False),
        Column("payload", JSONB, nullable=False),
        Column("traceparent", Text),  # the trace the event was made in, continued by the publisher
        Column("published_at", DateTime(timezone=True)),
        # the publisher reads only the rows that are not published yet
        Index("outbox_unpublished", "seq", postgresql_where=text("published_at IS NULL")),
    )


# The table the library itself queries; it has the same shape as the one in the service's metadata.
OUTBOX = outbox_table(MetaData())
