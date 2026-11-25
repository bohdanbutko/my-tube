import json
from collections.abc import Awaitable, Callable
from uuid import UUID

from mytube_common.events import EventEnvelope

from user.application.create_profile import CreateProfile

IDENTITY_TOPIC = "identity-events"
USER_REGISTERED = "mytube.auth.UserRegistered"

# A tolerant reader (event-contracts.md): only the field this service uses. It is not registered anywhere, the schema of
# an event belongs to the service that publishes it.
READER_SCHEMAS = {
    USER_REGISTERED: json.dumps(
        {
            "type": "record",
            "name": "UserRegistered",
            "namespace": "mytube.auth",
            "fields": [{"name": "user_id", "type": "string"}],
        }
    )
}

Handler = Callable[[EventEnvelope], Awaitable[None]]


def event_handlers(create_profile: CreateProfile) -> dict[str, Handler]:
    """The integration events of the other services as calls of the application, by the type of the event."""

    async def on_user_registered(event: EventEnvelope) -> None:
        await create_profile(UUID(event.payload["user_id"]))

    return {USER_REGISTERED: on_user_registered}
