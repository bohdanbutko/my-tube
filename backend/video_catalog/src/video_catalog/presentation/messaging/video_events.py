import json
from uuid import UUID

from mytube_common.events import EventEnvelope
from mytube_common.kafka import Handler

from video_catalog.application.commands.mark_video_failed import MarkVideoFailed, MarkVideoFailedHandler
from video_catalog.application.commands.mark_video_ready import MarkVideoReady, MarkVideoReadyHandler
from video_catalog.application.commands.register_uploaded_video import (
    RegisterUploadedVideo,
    RegisterUploadedVideoHandler,
)
from video_catalog.application.commands.restart_processing import RestartProcessing, RestartProcessingHandler
from video_catalog.domain.player_data import PlayerData, Rendition

UPLOADS_TOPIC = "video-uploads"
PROCESSING_TOPIC = "video-processing"
UPLOADED = "mytube.video_uploading.VideoUploaded"
RETRY_REQUESTED = "mytube.video_uploading.ProcessingRetryRequested"
READY = "mytube.video_processing.VideoReady"
FAILED = "mytube.video_processing.VideoFailed"


def _record(name: str, namespace: str, fields: list[dict]) -> str:
    return json.dumps({"type": "record", "name": name, "namespace": namespace, "fields": fields})


def _strings(*names: str) -> list[dict]:
    return [{"name": name, "type": "string"} for name in names]


# A tolerant reader (event-contracts.md): only the fields this service uses. They are not registered anywhere, the
# schema of an event belongs to the service that publishes it.
READER_SCHEMAS = {
    UPLOADED: _record(
        "VideoUploaded", "mytube.video_uploading", _strings("video_id", "author_id", "title", "description")
    ),
    RETRY_REQUESTED: _record("ProcessingRetryRequested", "mytube.video_uploading", _strings("video_id")),
    READY: _record(
        "VideoReady",
        "mytube.video_processing",
        [
            *_strings("video_id", "bucket", "master_playlist_key", "preview_key"),
            {"name": "duration_seconds", "type": "double"},
            {
                "name": "renditions",
                "type": {
                    "type": "array",
                    "items": {
                        "type": "record",
                        "name": "Rendition",
                        "fields": [
                            {"name": "name", "type": "string"},
                            {"name": "width", "type": "int"},
                            {"name": "height", "type": "int"},
                            {"name": "bitrate", "type": "long"},
                            {"name": "playlist_key", "type": "string"},
                        ],
                    },
                },
            },
        ],
    ),
    FAILED: _record("VideoFailed", "mytube.video_processing", _strings("video_id", "reason", "message")),
}


def video_event_handlers(
    register: RegisterUploadedVideoHandler,
    ready: MarkVideoReadyHandler,
    failed: MarkVideoFailedHandler,
    restart: RestartProcessingHandler,
) -> dict[str, Handler]:
    """The integration events of the other services as commands, by the type of the event."""

    async def on_uploaded(event: EventEnvelope) -> None:
        p = event.payload
        await register(
            RegisterUploadedVideo(UUID(p["video_id"]), UUID(p["author_id"]), p["title"], p["description"], event.time)
        )

    async def on_ready(event: EventEnvelope) -> None:
        p = event.payload
        player_data = PlayerData(
            bucket=p["bucket"],
            master_playlist_key=p["master_playlist_key"],
            preview_key=p["preview_key"],
            duration_seconds=p["duration_seconds"],
            renditions=tuple(Rendition(**rendition) for rendition in p["renditions"]),
        )
        await ready(MarkVideoReady(UUID(p["video_id"]), player_data, ready_at=event.time))

    async def on_failed(event: EventEnvelope) -> None:
        p = event.payload
        await failed(MarkVideoFailed(UUID(p["video_id"]), p["reason"], p["message"], event.time))

    async def on_retry_requested(event: EventEnvelope) -> None:
        await restart(RestartProcessing(UUID(event.payload["video_id"]), event.time))

    return {UPLOADED: on_uploaded, RETRY_REQUESTED: on_retry_requested, READY: on_ready, FAILED: on_failed}
