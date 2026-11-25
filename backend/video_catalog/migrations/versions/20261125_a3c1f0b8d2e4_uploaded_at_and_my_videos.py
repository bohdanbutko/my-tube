"""the time of the upload, and the index of "my videos"

Revision ID: a3c1f0b8d2e4
Revises: 7e8d91bb7e6d
Create Date: 2026-11-25 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "a3c1f0b8d2e4"
down_revision = "7e8d91bb7e6d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True))
    # The time of the upload event of the old videos is not kept: the time they became ready is the closest, and a video
    # that is still waiting gets the time of this migration. Only a video with an author is listed, and it has the time.
    op.execute("UPDATE videos SET uploaded_at = COALESCE(ready_at, now()) WHERE author_id IS NOT NULL")
    op.create_index(
        "videos_by_author",
        "videos",
        ["author_id", "uploaded_at", "video_id"],
        postgresql_ops={"uploaded_at": "DESC", "video_id": "DESC"},
    )


def downgrade() -> None:
    op.drop_index("videos_by_author", table_name="videos")
    op.drop_column("videos", "uploaded_at")
