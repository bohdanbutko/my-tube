import json
from pathlib import Path
from uuid import uuid7

import pytest
from fastavro import parse_schema, validate
from mytube_common.kafka import load_schemas

from video_processing.adapters.outbound.postgres.events import to_message
from video_processing.domain.events import DomainEvent, FailureReason, Rendition, VideoFailed, VideoReady

SCHEMAS = Path(__file__).parents[2] / "schemas" / "video-processing"

EVENTS: list[DomainEvent] = [
    VideoReady(
        video_id=uuid7(),
        bucket="processed-videos",
        master_playlist_key="a/hls/master.m3u8",
        preview_key="a/preview.jpg",
        duration_seconds=12.5,
        renditions=(
            Rendition("1080p", 1920, 1080, 5_000_000_000, "a/hls/1080p/index.m3u8"),  # a long, not an int
            Rendition("360p", 640, 360, 800_000, "a/hls/360p/index.m3u8"),
        ),
    ),
    VideoFailed(video_id=uuid7(), reason=FailureReason.NOT_A_VIDEO, message="the file has no video stream"),
]


@pytest.mark.parametrize("event", EVENTS, ids=["VideoReady", "VideoFailed"])
def test_the_message_of_an_event_matches_its_avro_schema_and_its_topic_folder(event: DomainEvent):
    topic, envelope = to_message(event)

    schemas = load_schemas(SCHEMAS)
    assert topic == SCHEMAS.name
    assert envelope.type in schemas  # the type of the envelope is the full name of the record
    validate(envelope.payload, parse_schema(json.loads(schemas[envelope.type])), strict=True)
