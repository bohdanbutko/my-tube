import json
from collections.abc import Awaitable, Callable
from uuid import UUID

from mytube_common.events import EventEnvelope

from notification.application.notifications import Notifications

IDENTITY_TOPIC = "identity-events"
UPLOADS_TOPIC = "video-uploads"
PROCESSING_TOPIC = "video-processing"
RESETS_TOPIC = "password-resets"
USER_REGISTERED = "mytube.auth.UserRegistered"
USER_EMAIL_CHANGED = "mytube.auth.UserEmailChanged"
PASSWORD_RESET_REQUESTED = "mytube.auth.PasswordResetRequested"
VIDEO_UPLOADED = "mytube.video_uploading.VideoUploaded"
VIDEO_READY = "mytube.video_processing.VideoReady"
VIDEO_FAILED = "mytube.video_processing.VideoFailed"


def _record(name: str, namespace: str, *fields: str) -> str:
    return json.dumps(
        {
            "type": "record",
            "name": name,
            "namespace": namespace,
            "fields": [{"name": field, "type": "string"} for field in fields],
        }
    )


# A tolerant reader (event-contracts.md): only the fields this service uses. They are not registered anywhere, the
# schema of an event belongs to the service that publishes it.
READER_SCHEMAS = {
    USER_REGISTERED: _record("UserRegistered", "mytube.auth", "user_id", "email"),
    USER_EMAIL_CHANGED: _record("UserEmailChanged", "mytube.auth", "user_id", "new_email"),
    PASSWORD_RESET_REQUESTED: _record("PasswordResetRequested", "mytube.auth", "email", "reset_link"),
    VIDEO_UPLOADED: _record("VideoUploaded", "mytube.video_uploading", "video_id", "author_id", "title"),
    VIDEO_READY: _record("VideoReady", "mytube.video_processing", "video_id"),
    VIDEO_FAILED: _record("VideoFailed", "mytube.video_processing", "video_id", "reason", "message"),
}

Handler = Callable[[EventEnvelope], Awaitable[None]]


def event_handlers(notifications: Notifications) -> dict[str, Handler]:
    """The integration events of the other services as calls of the application, by the type of the event."""

    async def on_user_registered(event: EventEnvelope) -> None:
        p = event.payload
        await notifications.user_registered(UUID(p["user_id"]), p["email"])

    async def on_user_email_changed(event: EventEnvelope) -> None:
        p = event.payload
        await notifications.email_changed(UUID(p["user_id"]), p["new_email"])

    async def on_password_reset_requested(event: EventEnvelope) -> None:
        p = event.payload
        await notifications.password_reset_requested(event.id, p["email"], p["reset_link"])

    async def on_video_uploaded(event: EventEnvelope) -> None:
        p = event.payload
        await notifications.video_uploaded(UUID(p["video_id"]), UUID(p["author_id"]), p["title"])

    async def on_video_ready(event: EventEnvelope) -> None:
        await notifications.video_ready(UUID(event.payload["video_id"]))

    async def on_video_failed(event: EventEnvelope) -> None:
        p = event.payload
        await notifications.video_failed(UUID(p["video_id"]), p["reason"], p["message"])

    return {
        USER_REGISTERED: on_user_registered,
        USER_EMAIL_CHANGED: on_user_email_changed,
        PASSWORD_RESET_REQUESTED: on_password_reset_requested,
        VIDEO_UPLOADED: on_video_uploaded,
        VIDEO_READY: on_video_ready,
        VIDEO_FAILED: on_video_failed,
    }
