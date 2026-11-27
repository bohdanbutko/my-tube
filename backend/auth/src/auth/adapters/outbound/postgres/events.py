from typing import Any
from uuid import UUID

from mytube_common.events import EventEnvelope

from auth.domain.events import DomainEvent, PasswordResetRequested, UserEmailChanged, UserRegistered

SOURCE = "auth"
IDENTITY_EVENTS = "identity-events"
PASSWORD_RESETS = "password-resets"
# The schemas of the identity events still have the field `email`, with a default, so that the readers that know it
# keep working; the next release removes it (0045, FULL_TRANSITIVE needs the two steps).
REMOVED_EMAIL = ""


def _message(topic: str, type: str, user_id: UUID, fields: dict[str, Any]) -> tuple[str, EventEnvelope]:
    envelope = EventEnvelope.create(
        type=f"mytube.auth.{type}", source=SOURCE, key=str(user_id), payload={"user_id": str(user_id), **fields}
    )
    return topic, envelope


def to_message(event: DomainEvent) -> tuple[str, EventEnvelope]:
    """The topic and the envelope of an event; the names and fields follow the Avro schema of the event."""
    match event:
        case UserRegistered(user_id=user_id):
            return _message(IDENTITY_EVENTS, "UserRegistered", user_id, {"email": REMOVED_EMAIL})
        case UserEmailChanged(user_id=user_id):
            return _message(IDENTITY_EVENTS, "UserEmailChanged", user_id, {"email": REMOVED_EMAIL})
        case PasswordResetRequested(user_id=user_id, email=email, reset_link=reset_link):
            fields = {"email": email.value, "reset_link": reset_link}
            return _message(PASSWORD_RESETS, "PasswordResetRequested", user_id, fields)
