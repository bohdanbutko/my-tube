from dataclasses import dataclass


@dataclass(frozen=True)
class Rendition:
    name: str  # for example "720p"
    width: int
    height: int
    bitrate: int  # bits per second
    playlist_key: str


@dataclass(frozen=True)
class PlayerData:
    bucket: str
    master_playlist_key: str
    preview_key: str
    duration_seconds: float
    renditions: tuple[Rendition, ...]
