"""the version of the structure of each stored event

Revision ID: c8e5f3b2a1d6
Revises: b7d4e2a91c05
Create Date: 2026-11-25 17:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c8e5f3b2a1d6"
down_revision = "b7d4e2a91c05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every record stored so far has the first structure of its event: that is what the default says.
    op.add_column(
        "video_events", sa.Column("schema_version", sa.Integer(), server_default=sa.text("1"), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("video_events", "schema_version")
