"""the password-reset events whose email was sent

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-11-25 23:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "f3a4b5c6d7e8"
down_revision = "e2f3a4b5c6d7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reset_emails", sa.Column("event_id", sa.Uuid(), nullable=False), sa.PrimaryKeyConstraint("event_id")
    )


def downgrade() -> None:
    op.drop_table("reset_emails")
