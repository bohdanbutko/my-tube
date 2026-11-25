"""the trace an event was made in, kept in the outbox

Revision ID: b8c9d0e1f2a3
Revises: 2bbcb3be28ee
Create Date: 2026-11-25 21:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "b8c9d0e1f2a3"
down_revision = "2bbcb3be28ee"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The events saved before this have none: the publisher publishes them without a trace, as before.
    op.add_column("outbox", sa.Column("traceparent", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("outbox", "traceparent")
