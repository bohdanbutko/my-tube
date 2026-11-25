"""the event store, filled from the videos that exist

Revision ID: b7d4e2a91c05
Revises: a3c1f0b8d2e4
Create Date: 2026-11-25 15:00:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b7d4e2a91c05"
down_revision = "a3c1f0b8d2e4"
branch_labels = None
depends_on = None

# A frozen copy of what the migration needs: a migration must not follow the code that changes later.
videos = sa.table(
    "videos",
    sa.column("video_id", sa.Uuid),
    sa.column("status", sa.Text),
    sa.column("author_id", sa.Uuid),
    sa.column("title", sa.Text),
    sa.column("description", sa.Text),
    sa.column("bucket", sa.Text),
    sa.column("master_playlist_key", sa.Text),
    sa.column("preview_key", sa.Text),
    sa.column("duration_seconds", sa.Double),
    sa.column("renditions", postgresql.JSONB),
    sa.column("uploaded_at", sa.DateTime(timezone=True)),
    sa.column("ready_at", sa.DateTime(timezone=True)),
    sa.column("failure_reason", sa.Text),
    sa.column("failure_message", sa.Text),
)
video_events = sa.table(
    "video_events",
    sa.column("video_id", sa.Uuid),
    sa.column("version", sa.Integer),
    sa.column("type", sa.Text),
    sa.column("data", postgresql.JSONB),
)


def upgrade() -> None:
    op.create_table(
        "video_events",
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("video_id", "version"),
    )
    # The state of the videos that exist is told as the events that lead to it. The real times of the first events were
    # not kept (see the migration before this one), so the events carry the times the rows have.
    connection = op.get_bind()
    for row in connection.execute(sa.select(videos).order_by(videos.c.video_id)).mappings():
        events = []
        if row["author_id"] is not None:
            events.append(
                (
                    "UploadRegistered",
                    {
                        "author_id": str(row["author_id"]),
                        "title": row["title"],
                        "description": row["description"],
                        "at": row["uploaded_at"].isoformat(),
                    },
                )
            )
        if row["status"] == "ready":
            player_data = {
                "bucket": row["bucket"],
                "master_playlist_key": row["master_playlist_key"],
                "preview_key": row["preview_key"],
                "duration_seconds": row["duration_seconds"],
                "renditions": row["renditions"],
            }
            events.append(("VideoBecameReady", {"player_data": player_data, "at": row["ready_at"].isoformat()}))
        elif row["status"] == "failed":
            events.append(("ProcessingFailed", {"reason": row["failure_reason"], "message": row["failure_message"]}))
        if events:
            op.bulk_insert(
                video_events,
                [
                    {"video_id": row["video_id"], "version": version, "type": event_type, "data": data}
                    for version, (event_type, data) in enumerate(events, start=1)
                ],
            )


def downgrade() -> None:
    op.drop_table("video_events")
