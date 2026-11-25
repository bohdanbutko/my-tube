from sqlalchemy import Column, Index, MetaData, Table, Text, Uuid, text

metadata = MetaData()

# The directory of the addresses: filled from the events of `auth`, so the service never asks `auth`.
emails = Table(
    "emails",
    metadata,
    Column("user_id", Uuid, primary_key=True),
    Column("email", Text, nullable=False),
)

# What is known of each video to tell its author. The events come from three topics in any order, so every column but
# the id may be empty until the event that fills it is read.
videos = Table(
    "videos",
    metadata,
    Column("video_id", Uuid, primary_key=True),
    Column("author_id", Uuid),
    Column("title", Text),
    Column("outcome", Text),
    Column("failure_reason", Text),
    Column("failure_message", Text),
    Column("notified", Text),
)

# The videos with a result the author has not been told, found by the author when the address of the author arrives.
Index(
    "videos_waiting",
    videos.c.author_id,
    postgresql_where=text("outcome IS NOT NULL AND outcome IS DISTINCT FROM notified"),
)
