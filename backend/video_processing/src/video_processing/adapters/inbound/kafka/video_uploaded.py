import json
from uuid import UUID

from mytube_common.events import EventEnvelope

from video_processing.application.enqueue_transcoding import EnqueueTranscoding
from video_processing.domain.job import RawFile

TOPIC = "video-uploads"
EVENT_TYPE = "mytube.video_uploading.VideoUploaded"  # the full name of the record, which is the type of the envelope

# The consumer reads with a schema of its own that has only the fields it uses (a tolerant reader, event-contracts.md):
# a field the publisher adds or drops later does not touch this service. It is not registered anywhere: the schema of
# the event belongs to the service that publishes it.
READER_SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "VideoUploaded",
        "namespace": "mytube.video_uploading",
        "fields": [
            {"name": "video_id", "type": "string"},
            {"name": "bucket", "type": "string"},
            {"name": "object_key", "type": "string"},
            {"name": "content_type", "type": "string"},
            {"name": "size", "type": "long"},
        ],
    }
)


def video_uploaded_handler(enqueue: EnqueueTranscoding):
    async def handle(envelope: EventEnvelope) -> None:
        payload = envelope.payload
        source = RawFile(payload["bucket"], payload["object_key"], payload["content_type"], payload["size"])
        await enqueue(UUID(payload["video_id"]), source)

    return handle
