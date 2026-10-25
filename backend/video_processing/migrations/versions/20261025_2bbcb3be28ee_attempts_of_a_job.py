"""attempts of a job

Revision ID: 2bbcb3be28ee
Revises: bcc941539fa9
Create Date: 2026-10-25 19:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "2bbcb3be28ee"
down_revision = "bcc941539fa9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processing_jobs", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("processing_jobs", "attempts")
