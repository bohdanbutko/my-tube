"""How a domain event is written in the event store and read back. Stored records are kept for ever, so this is the
place where an old record is upgraded when an event changes (E6-S9)."""

from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from video_catalog.domain.events import ProcessingFailed, UploadRegistered, VideoBecameReady, VideoEvent
from video_catalog.domain.player_data import PlayerData, Rendition


def to_record(event: VideoEvent) -> tuple[str, dict[str, Any]]:
    """The type and the JSON data of an event."""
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
        case ProcessingFailed():
            data = {"reason": event.reason, "message": event.message}
    return type(event).__name__, data


def from_record(event_type: str, data: dict[str, Any]) -> VideoEvent:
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
        case "ProcessingFailed":
            return ProcessingFailed(data["reason"], data["message"])
        case _:
            raise ValueError(f"unknown event type in the event store: {event_type}")
