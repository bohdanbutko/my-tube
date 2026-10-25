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
)
