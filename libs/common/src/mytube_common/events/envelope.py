from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Self
from uuid import UUID, uuid7

from mytube_common.tracing import current_traceparent, is_traceparent

SPEC_VERSION = "1.0"


class InvalidEnvelope(ValueError):
    pass


@dataclass(frozen=True)
class EventEnvelope:
    """CloudEvents-style metadata of an integration event.

    The attributes travel as Kafka headers, `key` is the Kafka message key, `payload` (JSON-compatible
    business data) becomes the Avro value. Avro serialization is not done here: the outbox stores the
    envelope inside a database transaction, where the Schema Registry must not be called.
    """

    id: UUID
    type: str  # full Avro record name, e.g. mytube.auth.UserRegistered
    source: str  # the publishing service, e.g. auth
    time: datetime  # aware, UTC
    key: str  # id of the entity, keeps its events ordered
    payload: Mapping[str, Any]
    # The trace the event was made in (W3C `traceparent`): the publisher and the consumer continue it. It describes how
    # the event travels, not what it is, so two events that differ only in it are equal.
    traceparent: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        for name in ("type", "source", "key"):
            if not getattr(self, name).strip():
                raise InvalidEnvelope(f"{name} must not be blank")
        offset = self.time.utcoffset()
        if offset is None:
            raise InvalidEnvelope("time must have a time zone")
        if offset != timedelta(0):
            raise InvalidEnvelope("time must be in UTC")

    @classmethod
    def create(
        cls,
        type: str,
        source: str,
        key: str,
        payload: Mapping[str, Any],
        id: UUID | None = None,
        time: datetime | None = None,
        traceparent: str | None = None,
    ) -> Self:
        """`traceparent` is the trace context of the span the event is made in, unless it is given."""
        return cls(
            id or uuid7(), type, source, time or datetime.now(UTC), key, payload, traceparent or current_traceparent()
        )

    def to_headers(self) -> dict[str, bytes]:
        time = self.time.isoformat(timespec="microseconds").removesuffix("+00:00") + "Z"
        values = {
            "ce_specversion": SPEC_VERSION,
            "ce_id": str(self.id),
            "ce_type": self.type,
            "ce_source": self.source,
            "ce_time": time,
        }
        if self.traceparent:
            values["traceparent"] = self.traceparent
        return {name: value.encode() for name, value in values.items()}

    @classmethod
    def from_headers(
        cls,
        headers: Mapping[str, bytes | str] | Iterable[tuple[str, bytes | str]],
        key: str,
        payload: Mapping[str, Any],
    ) -> Self:
        pairs = headers.items() if isinstance(headers, Mapping) else headers
        text = {name: value.decode() if isinstance(value, bytes) else value for name, value in pairs}

        def required(name: str) -> str:
            if name not in text:
                raise InvalidEnvelope(f"missing header {name}")
            return text[name]

        try:
            id = UUID(required("ce_id"))
        except ValueError:
            raise InvalidEnvelope("header ce_id is not a UUID") from None
        try:
            time = datetime.fromisoformat(required("ce_time"))
        except ValueError:
            raise InvalidEnvelope("header ce_time is not a date and time") from None
        if time.tzinfo is None:
            raise InvalidEnvelope("header ce_time has no time zone")
        traceparent = text.get("traceparent")
        return cls(
            id,
            required("ce_type"),
            required("ce_source"),
            time.astimezone(UTC),
            key,
            payload,
            traceparent if is_traceparent(traceparent) else None,
        )
