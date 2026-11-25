from mytube_common.events import EventEnvelope

from auth.domain.events import DomainEvent, PasswordResetRequested, UserEmailChanged, UserRegistered

SOURCE = "auth"
IDENTITY_EVENTS = "identity-events"
PASSWORD_RESETS = "password-resets"


class OutboxEvents:
    """Collects the events of a unit of work; the unit of work writes them to the outbox on commit."""

    def __init__(self) -> None:
        self.collected: list[DomainEvent] = []

    def add(self, event: DomainEvent) -> None:
        self.collected.append(event)


def to_message(event: DomainEvent) -> tuple[str, EventEnvelope]:
    """The topic and the envelope of an event; the names and fields follow the Avro schema of the event."""
    match event:
        case UserRegistered(user_id=user_id, email=email):
            envelope = EventEnvelope.create(
                type="mytube.auth.UserRegistered",
                source=SOURCE,
                key=str(user_id),
                payload={"user_id": str(user_id), "email": email.value},
            )
            return IDENTITY_EVENTS, envelope
        case UserEmailChanged(user_id=user_id, email=email):
            envelope = EventEnvelope.create(
                type="mytube.auth.UserEmailChanged",
                source=SOURCE,
                key=str(user_id),
                payload={"user_id": str(user_id), "new_email": email.value},
            )
            return IDENTITY_EVENTS, envelope
        case PasswordResetRequested(user_id=user_id, email=email, reset_link=reset_link):
            envelope = EventEnvelope.create(
                type="mytube.auth.PasswordResetRequested",
                source=SOURCE,
                key=str(user_id),
                payload={"user_id": str(user_id), "email": email.value, "reset_link": reset_link},
            )
            return PASSWORD_RESETS, envelope
