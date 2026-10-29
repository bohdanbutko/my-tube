from sqlalchemy import Column, DateTime, Double, MetaData, Table, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# A video is made from events of two topics in any order, so every column but the id and the status may be empty
# until the event that fills it is read.
videos = Table(
    "videos",
    metadata,
    Column("video_id", Uuid, primary_key=True),
    Column("status", Text, nullable=False),
    Column("author_id", Uuid),
    Column("title", Text),
    Column("description", Text),
    Column("bucket", Text),
    Column("master_playlist_key", Text),
    Column("preview_key", Text),
    Column("duration_seconds", Double),
    Column("renditions", JSONB(none_as_null=True)),
    Column("ready_at", DateTime(timezone=True)),
    Column("failure_reason", Text),
    Column("failure_message", Text),
)
