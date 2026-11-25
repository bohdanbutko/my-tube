from datetime import UTC, datetime
from uuid import uuid7

import pytest
from alembic import command
from alembic_support import alembic_config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

pytestmark = pytest.mark.integration

BEFORE = "a3c1f0b8d2e4"  # the migration before the event store


def test_the_videos_that_exist_get_the_events_that_lead_to_their_state(postgres_url: str):
    admin = create_engine(postgres_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("CREATE DATABASE event_store_migration"))
    url = make_url(postgres_url).set(database="event_store_migration").render_as_string(hide_password=False)
    ready, failed, waiting, unknown = uuid7(), uuid7(), uuid7(), uuid7()
    author = uuid7()
    uploaded_at = datetime(2026, 10, 29, 11, 0, tzinfo=UTC)
    ready_at = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)

    command.upgrade(alembic_config(url), BEFORE)
    engine = create_engine(url)
    with engine.begin() as connection:
        insert = text(
            "INSERT INTO videos (video_id, status, author_id, title, description, uploaded_at, bucket,"
            " master_playlist_key, preview_key, duration_seconds, renditions, ready_at, failure_reason,"
            " failure_message)"
            " VALUES (:id, :status, :author, :title, 'A text', :uploaded_at, :bucket, :master, :preview, :duration,"
            " CAST(:renditions AS jsonb), :ready_at, :reason, :message)"
        )
        empty = dict(author=author, title="A title", uploaded_at=uploaded_at, bucket=None, master=None, preview=None)
        empty |= dict(duration=None, renditions=None, ready_at=None, reason=None, message=None)
        connection.execute(
            insert,
            [
                empty
                | dict(
                    id=ready,
                    status="ready",
                    bucket="processed-videos",
                    master="v/master.m3u8",
                    preview="v/preview.jpg",
                    duration=12.5,
                    renditions='[{"name": "360p", "width": 640, "height": 360, "bitrate": 1, "playlist_key": "p"}]',
                    ready_at=ready_at,
                ),
                empty | dict(id=failed, status="failed", reason="not_a_video", message="no video stream"),
                empty | dict(id=waiting, status="uploaded"),
                # a ready event was read before the upload event: no author yet
                empty
                | dict(id=unknown, status="failed", author=None, title=None, uploaded_at=None, reason="x", message="y"),
            ],
        )

    command.upgrade(alembic_config(url), "head")

    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT video_id, version, type, data FROM video_events ORDER BY video_id, version")
        ).all()
    types = {}
    for video_id, version, event_type, _data in stored:
        types.setdefault(video_id, []).append((version, event_type))
    assert types == {
        ready: [(1, "UploadRegistered"), (2, "VideoBecameReady")],
        failed: [(1, "UploadRegistered"), (2, "ProcessingFailed")],
        waiting: [(1, "UploadRegistered")],
        unknown: [(1, "ProcessingFailed")],
    }
    became_ready = next(data for _, _, event_type, data in stored if event_type == "VideoBecameReady")
    assert became_ready["at"] == ready_at.isoformat()
    assert became_ready["player_data"]["master_playlist_key"] == "v/master.m3u8"
    assert became_ready["player_data"]["renditions"][0]["height"] == 360
    engine.dispose()
    admin.dispose()
