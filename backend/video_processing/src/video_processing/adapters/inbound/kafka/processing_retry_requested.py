import json
from uuid import UUID

from mytube_common.events import EventEnvelope

from video_processing.application.retry_transcoding import RetryTranscoding

EVENT_TYPE = "mytube.video_uploading.ProcessingRetryRequested"

# A tolerant reader (event-contracts.md): the only field this service uses.
READER_SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "ProcessingRetryRequested",
        "namespace": "mytube.video_uploading",
        "fields": [{"name": "video_id", "type": "string"}],
    }
)


def processing_retry_requested_handler(retry: RetryTranscoding):
    async def handle(envelope: EventEnvelope) -> None:
        await retry(UUID(envelope.payload["video_id"]))

    return handle
