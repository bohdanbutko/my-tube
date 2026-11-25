"""the inbox of the application, and what was emailed apart from what was announced

Revision ID: e2f3a4b5c6d7
Revises: d1a2b3c4e5f6
Create Date: 2026-11-25 19:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "e2f3a4b5c6d7"
down_revision = "d1a2b3c4e5f6"
branch_labels = None
depends_on = None

WAITING = "outcome IS NOT NULL AND outcome IS DISTINCT FROM emailed"


def upgrade() -> None:
    op.drop_index("videos_waiting", table_name="videos")  # its condition names the column that is renamed
    op.alter_column("videos", "notified", new_column_name="emailed")
    op.add_column("videos", sa.Column("announced", sa.Text(), nullable=True))
    # The results that were told before the inbox existed are not announced now.
    op.execute("UPDATE videos SET announced = outcome")
    op.create_index("videos_waiting", "videos", ["author_id"], postgresql_where=WAITING)
    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("notifications_by_user", "notifications", ["user_id", "id"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_index("videos_waiting", table_name="videos")
    op.drop_column("videos", "announced")
    op.alter_column("videos", "emailed", new_column_name="notified")
    op.create_index(
        "videos_waiting",
        "videos",
        ["author_id"],
        postgresql_where="outcome IS NOT NULL AND outcome IS DISTINCT FROM notified",
    )
