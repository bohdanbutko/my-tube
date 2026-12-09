"""how many times the author asked for the processing again (a limit per video, I-57)

Revision ID: c1d2e3f4a5b6
Revises: a7b8c9d0e1f2
Create Date: 2026-12-09 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c1d2e3f4a5b6"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("uploads", sa.Column("retry_requests", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("uploads", "retry_requests")
