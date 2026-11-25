from sqlalchemy import BigInteger, Column, DateTime, Identity, Index, MetaData, Table, Text, Uuid, func, text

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
    Column("emailed", Text),  # the result the author was emailed
    Column("announced", Text),  # the result the author was told in the application (the inbox)
)

# The videos with a result the author has not been told, found by the author when the address of the author arrives.
Index(
    "videos_waiting",
    videos.c.author_id,
    postgresql_where=text("outcome IS NOT NULL AND outcome IS DISTINCT FROM emailed"),
)

# The password-reset events whose email was sent: an event that is delivered again sends nothing (E8-S6).
reset_emails = Table("reset_emails", metadata, Column("event_id", Uuid, primary_key=True))

# What the authors are told in the application. The real-time stream of the HTTP side reads it, so the process that
# reads the events and the one that serves the browser need no other link; the number is the id of the stream event.
notifications = Table(
    "notifications",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("user_id", Uuid, nullable=False),
    Column("video_id", Uuid, nullable=False),
    Column("kind", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("message", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
Index("notifications_by_user", notifications.c.user_id, notifications.c.id)
