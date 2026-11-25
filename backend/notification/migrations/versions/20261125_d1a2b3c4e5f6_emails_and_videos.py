"""the directory of addresses and the videos to tell about

Revision ID: d1a2b3c4e5f6
Revises:
Create Date: 2026-11-25 18:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "d1a2b3c4e5f6"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "emails",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "videos",
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column("notified", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("video_id"),
    )
    op.create_index(
        "videos_waiting",
        "videos",
        ["author_id"],
        postgresql_where="outcome IS NOT NULL AND outcome IS DISTINCT FROM notified",
    )


def downgrade() -> None:
    op.drop_index("videos_waiting", table_name="videos")
    op.drop_table("videos")
    op.drop_table("emails")
