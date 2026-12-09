from mytube_common.outbox import outbox_table
from sqlalchemy import BigInteger, Column, DateTime, Integer, MetaData, Table, Text, Uuid

metadata = MetaData()

# An upload of a video file in parts (0036). The id is the id of the video; the file is in the storage, not here.
uploads = Table(
    "uploads",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("author_id", Uuid, nullable=False),
    Column("title", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("content_type", Text, nullable=False),
    Column("size", BigInteger, nullable=False),  # bytes; a video does not fit into 32 bits
    Column("part_size", Integer, nullable=False),
    Column("storage_upload_id", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("retry_requests", Integer, nullable=False, server_default="0"),
)

# The events of the service wait here until the outbox publisher sends them (0030).
outbox = outbox_table(metadata)
