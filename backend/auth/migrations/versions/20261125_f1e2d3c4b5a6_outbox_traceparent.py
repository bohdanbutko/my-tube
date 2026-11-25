"""the trace an event was made in, kept in the outbox

Revision ID: f1e2d3c4b5a6
Revises: d4d49626a3c4
Create Date: 2026-11-25 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "f1e2d3c4b5a6"
down_revision = "d4d49626a3c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The events saved before this have none: the publisher publishes them without a trace, as before.
    op.add_column("outbox", sa.Column("traceparent", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("outbox", "traceparent")
