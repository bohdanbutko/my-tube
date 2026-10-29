"""index of the feed

Revision ID: 7e8d91bb7e6d
Revises: 7539f1682bbb
Create Date: 2026-10-29 21:00:00.000000
"""

from alembic import op

revision = "7e8d91bb7e6d"
down_revision = "7539f1682bbb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "videos_feed",
        "videos",
        ["ready_at", "video_id"],
        postgresql_where="status = 'ready' AND author_id IS NOT NULL",
        postgresql_ops={"ready_at": "DESC", "video_id": "DESC"},
    )


def downgrade() -> None:
    op.drop_index("videos_feed", table_name="videos")
