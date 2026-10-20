from mytube_common.outbox import outbox_table
from sqlalchemy import Column, DateTime, ForeignKey, MetaData, Table, Text, UniqueConstraint, Uuid

metadata = MetaData()

EMAIL_UNIQUE = "accounts_email_key"

accounts = Table(
    "accounts",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("email", Text, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # the emails are stored normalized (lowercase), so a plain unique constraint is a case-insensitive one
    UniqueConstraint("email", name=EMAIL_UNIQUE),
)

# Only the hash of the secret is stored (0034); revoked_at is set by logout.
refresh_tokens = Table(
    "refresh_tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("account_id", Uuid, ForeignKey("accounts.id"), nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
)

# The events of the service wait here until the outbox publisher sends them (0030).
outbox = outbox_table(metadata)
