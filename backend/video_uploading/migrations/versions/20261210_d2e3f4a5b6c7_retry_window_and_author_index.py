"""the time of the last request to process again (the limit is for a window), and an index for the quota

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-12-10 10:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "d2e3f4a5b6c7"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("uploads", sa.Column("last_retry_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("uploads_author_created", "uploads", ["author_id", "created_at"])


def downgrade() -> None:
    op.drop_index("uploads_author_created", table_name="uploads")
    op.drop_column("uploads", "last_retry_requested_at")
