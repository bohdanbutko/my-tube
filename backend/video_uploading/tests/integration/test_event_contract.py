import json
from pathlib import Path
from uuid import uuid7

from fastavro import parse_schema, validate
from mytube_common.kafka import load_schemas

from video_uploading.adapters.outbound.postgres.events import to_message
from video_uploading.domain.events import ProcessingRetryRequested, VideoUploaded

SCHEMAS = Path(__file__).parents[2] / "schemas" / "video-uploads"


def test_the_message_of_video_uploaded_matches_its_avro_schema_and_its_topic_folder():
    event = VideoUploaded(
        video_id=uuid7(),
        author_id=uuid7(),
        title="Cats",
        description="",
        content_type="video/mp4",
        size=40 * 1024 * 1024 * 1024,  # a long, not an int
        object_key="a-video/source",
    )

    topic, envelope = to_message(event, bucket="raw-videos")

    schemas = load_schemas(SCHEMAS)
    assert topic == SCHEMAS.name
    assert envelope.type in schemas  # the type of the envelope is the full name of the record
    validate(envelope.payload, parse_schema(json.loads(schemas[envelope.type])), strict=True)


def test_the_message_of_processing_retry_requested_matches_its_avro_schema():
    topic, envelope = to_message(ProcessingRetryRequested(video_id=uuid7()), bucket="raw-videos")

    schemas = load_schemas(SCHEMAS)
    assert topic == SCHEMAS.name  # the same topic as the upload: the video is the key, so the order is kept
    assert envelope.type in schemas
    validate(envelope.payload, parse_schema(json.loads(schemas[envelope.type])), strict=True)
