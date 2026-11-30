"""whether a video that failed could be helped by processing it again

Revision ID: d9f6a4c3b2e7
Revises: c8e5f3b2a1d6
Create Date: 2026-11-30 17:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "d9f6a4c3b2e7"
down_revision = "c8e5f3b2a1d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("failure_retryable", sa.Boolean(), nullable=True))
    # The videos that failed before the column was there: the rule of the day (the same as the upcaster of the event).
    op.execute(
        "UPDATE videos SET failure_retryable = failure_reason NOT IN ('not_a_video', 'too_long', 'source_missing') "
        "WHERE status = 'failed'"
    )


def downgrade() -> None:
    op.drop_column("videos", "failure_retryable")
