"""drop the directory of the addresses: the address is asked of auth when an email is sent (0045)

Revision ID: a4b5c6d7e8f9
Revises: f3a4b5c6d7e8
Create Date: 2026-11-27 14:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "a4b5c6d7e8f9"
down_revision = "f3a4b5c6d7e8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("emails")
    op.drop_index("videos_waiting", table_name="videos")  # it served the videos that waited for an address


def downgrade() -> None:
    op.create_index(
        "videos_waiting",
        "videos",
        ["author_id"],
        postgresql_where="outcome IS NOT NULL AND outcome IS DISTINCT FROM emailed",
    )
    op.create_table(
        "emails",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("user_id"),
    )
