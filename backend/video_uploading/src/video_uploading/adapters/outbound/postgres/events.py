from mytube_common.events import EventEnvelope

from video_uploading.domain.events import DomainEvent, ProcessingRetryRequested, VideoUploaded

SOURCE = "video_uploading"
VIDEO_UPLOADS = "video-uploads"


def to_message(event: DomainEvent, bucket: str) -> tuple[str, EventEnvelope]:
    """The topic and the envelope of an event; the names and fields follow the Avro schema of the event.

    The bucket is a matter of the deployment, not of the domain, so it is added here.
    """
    match event:
        case VideoUploaded():
            envelope = EventEnvelope.create(
                type="mytube.video_uploading.VideoUploaded",
                source=SOURCE,
                key=str(event.video_id),
                payload={
                    "video_id": str(event.video_id),
                    "author_id": str(event.author_id),
                    "title": event.title,
                    "description": event.description,
                    "content_type": event.content_type,
                    "size": event.size,
                    "bucket": bucket,
                    "object_key": event.object_key,
                },
            )
            return VIDEO_UPLOADS, envelope
        case ProcessingRetryRequested():
            envelope = EventEnvelope.create(
                type="mytube.video_uploading.ProcessingRetryRequested",
                source=SOURCE,
                key=str(event.video_id),
                payload={"video_id": str(event.video_id)},
            )
            return VIDEO_UPLOADS, envelope
