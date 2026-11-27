from mytube_common.outbox import outbox_table
from sqlalchemy import Column, DateTime, ForeignKey, Integer, MetaData, Table, Text, UniqueConstraint, Uuid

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
    Column("replaced_by", Uuid),
)

# A link to set a new password: only the hash of the secret is stored, the link works once and for a short time.
password_reset_tokens = Table(
    "password_reset_tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("account_id", Uuid, ForeignKey("accounts.id"), nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)

# Attempts counted by a key (an email hash, an address): `failures` within the window that began at
# `window_started_at`; `locked_until` is set when a key reaches the limit (E14-S3).
attempt_counters = Table(
    "attempt_counters",
    metadata,
    Column("key", Text, primary_key=True),
    Column("failures", Integer, nullable=False),
    Column("window_started_at", DateTime(timezone=True), nullable=False),
    Column("locked_until", DateTime(timezone=True)),
)

# The events of the service wait here until the outbox publisher sends them (0030).
outbox = outbox_table(metadata)
