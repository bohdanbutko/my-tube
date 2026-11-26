from mytube_common.events import EventEnvelope

from video_processing.domain.events import DomainEvent, VideoFailed, VideoReady

SOURCE = "video_processing"
TOPIC = "video-processing"


def to_message(event: DomainEvent) -> tuple[str, EventEnvelope]:
    """The topic and the envelope of an event; the names and fields follow the Avro schemas of the events."""
    match event:
        case VideoReady():
            envelope = EventEnvelope.create(
                type="mytube.video_processing.VideoReady",
                source=SOURCE,
                key=str(event.video_id),
                payload={
                    "video_id": str(event.video_id),
                    "bucket": event.bucket,
                    "master_playlist_key": event.master_playlist_key,
                    "preview_key": event.preview_key,
                    "duration_seconds": event.duration_seconds,
                    "renditions": [
                        {
                            "name": r.name,
                            "width": r.width,
                            "height": r.height,
                            "bitrate": r.bitrate,
                            "playlist_key": r.playlist_key,
                        }
                        for r in event.renditions
                    ],
                },
            )
        case VideoFailed():
            envelope = EventEnvelope.create(
                type="mytube.video_processing.VideoFailed",
                source=SOURCE,
                key=str(event.video_id),
                payload={"video_id": str(event.video_id), "reason": event.reason.value, "message": event.message},
            )
    return TOPIC, envelope
