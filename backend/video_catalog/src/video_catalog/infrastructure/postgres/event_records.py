"""How a domain event is written in the event store and read back.

Stored records are kept for ever and never changed, so when the structure of an event changes the old records stay as
they were written. Each record has the version of the structure it was written in (`schema_version`); on reading, an
upcaster turns a record of an older version into the next one, until it is the latest, and the event is made from that.
"""

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from video_catalog.domain.events import (
    DetailsChanged,
    ProcessingFailed,
    ProcessingRestarted,
    UploadRegistered,
    VideoBecameReady,
    VideoEvent,
)
from video_catalog.domain.player_data import PlayerData, Rendition

type Data = dict[str, Any]

# The latest version of the events that changed; any other event is at version 1.
LATEST_VERSIONS = {"ProcessingFailed": 3}


def _failed_1_to_2(data: Data) -> Data:
    """Version 2 added `retryable`. The rule is copied here, not imported: it is the rule of the day the field was added
    and must not move when the domain changes it later (that would be a new version with its own upcaster)."""
    permanent = {"not_a_video", "too_long", "source_missing"}
    return {**data, "retryable": data["reason"] not in permanent}


def _failed_2_to_3(data: Data) -> Data:
    """Version 3 added `at`, the time of the event; what was stored before has none."""
    return {**data, "at": None}


# (type, the version it upgrades from) -> the step to the next version
UPCASTERS: dict[tuple[str, int], Callable[[Data], Data]] = {
    ("ProcessingFailed", 1): _failed_1_to_2,
    ("ProcessingFailed", 2): _failed_2_to_3,
}


def to_record(event: VideoEvent) -> tuple[str, int, Data]:
    """The type, the version of the structure, and the JSON data of an event."""
    match event:
        case UploadRegistered():
            data = {
                "author_id": str(event.author_id),
                "title": event.title,
                "description": event.description,
                "at": event.at.isoformat(),
            }
        case VideoBecameReady():
            data = {"player_data": asdict(event.player_data), "at": event.at.isoformat()}
        case DetailsChanged():
            data = {"title": event.title, "description": event.description}
        case ProcessingFailed():
            data = {
                "reason": event.reason,
                "message": event.message,
                "retryable": event.retryable,
                "at": event.at.isoformat() if event.at else None,
            }
        case ProcessingRestarted():
            data = {}
    event_type = type(event).__name__
    return event_type, LATEST_VERSIONS.get(event_type, 1), data


def _upcast(event_type: str, version: int, data: Data) -> Data:
    latest = LATEST_VERSIONS.get(event_type, 1)
    if version > latest:
        raise ValueError(
            f"the event store has version {version} of {event_type}, newer than this code knows ({latest})"
        )
    while version < latest:
        data = UPCASTERS[(event_type, version)](data)
        version += 1
    return data


def from_record(event_type: str, version: int, stored: Data) -> VideoEvent:
    data = _upcast(event_type, version, stored)
    match event_type:
        case "UploadRegistered":
            return UploadRegistered(
                UUID(data["author_id"]), data["title"], data["description"], datetime.fromisoformat(data["at"])
            )
        case "VideoBecameReady":
            player = data["player_data"]
            player_data = PlayerData(
                player["bucket"],
                player["master_playlist_key"],
                player["preview_key"],
                player["duration_seconds"],
                tuple(Rendition(**rendition) for rendition in player["renditions"]),
            )
            return VideoBecameReady(player_data, datetime.fromisoformat(data["at"]))
        case "DetailsChanged":
            return DetailsChanged(data["title"], data["description"])
        case "ProcessingFailed":
            at = datetime.fromisoformat(data["at"]) if data["at"] else None
            return ProcessingFailed(data["reason"], data["message"], data["retryable"], at)
        case "ProcessingRestarted":
            return ProcessingRestarted()
        case _:
            raise ValueError(f"unknown event type in the event store: {event_type}")
