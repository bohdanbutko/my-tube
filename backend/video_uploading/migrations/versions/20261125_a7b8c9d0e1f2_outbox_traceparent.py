"""the trace an event was made in, kept in the outbox

Revision ID: a7b8c9d0e1f2
Revises: 88579583df2e
Create Date: 2026-11-25 20:30:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "88579583df2e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The events saved before this have none: the publisher publishes them without a trace, as before.
    op.add_column("outbox", sa.Column("traceparent", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("outbox", "traceparent")
