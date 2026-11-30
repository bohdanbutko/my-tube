from sqlalchemy import Boolean, Column, DateTime, Double, Index, Integer, MetaData, Table, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# The projection of the event store (0040): one row per video with its present state, for the queries of the screens. A
# video is made from events of two topics in any order, so every column but the id and the status may be empty until
# the event that fills it is read.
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
    Column("uploaded_at", DateTime(timezone=True)),
    Column("ready_at", DateTime(timezone=True)),
    Column("failure_reason", Text),
    Column("failure_message", Text),
    Column("failure_retryable", Boolean),
)

# The feed: the ready videos that are described, newest first.
Index(
    "videos_feed",
    videos.c.ready_at.desc(),
    videos.c.video_id.desc(),
    postgresql_where=text("status = 'ready' AND author_id IS NOT NULL"),
)

# "My videos": the videos of one author in any status, newest upload first.
Index("videos_by_author", videos.c.author_id, videos.c.uploaded_at.desc(), videos.c.video_id.desc())

# The event store (0040): every event that happened to a video, appended and never changed. The key is also the guard
# of optimistic concurrency: two writers cannot both append version N of one video.
video_events = Table(
    "video_events",
    metadata,
    Column("video_id", Uuid, primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("type", Text, nullable=False),
    Column("schema_version", Integer, nullable=False, server_default=text("1")),
    Column("data", JSONB, nullable=False),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
