from mytube_common.outbox import outbox_table
from sqlalchemy import BigInteger, Column, DateTime, MetaData, Table, Text, Uuid

metadata = MetaData()

# The work of transcoding the raw file of a video: one row per video, the id of the video is the key, which makes a
# repeated event harmless. The raw file is as the event of the upload described it.
processing_jobs = Table(
    "processing_jobs",
    metadata,
    Column("video_id", Uuid, primary_key=True),
    Column("bucket", Text, nullable=False),
    Column("object_key", Text, nullable=False),
    Column("content_type", Text, nullable=False),
    Column("size", BigInteger, nullable=False),  # bytes; a video does not fit into 32 bits
    Column("status", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("enqueued_at", DateTime(timezone=True)),  # when the queue of the workers took the job
    Column("started_at", DateTime(timezone=True)),  # when a worker took it (last)
    Column("finished_at", DateTime(timezone=True)),  # when it became ready or failed
    Column("failure_reason", Text),  # why it failed: not_a_video, too_long, ...
)

# The events of the service wait here until the outbox publisher sends them (0030).
outbox = outbox_table(metadata)
