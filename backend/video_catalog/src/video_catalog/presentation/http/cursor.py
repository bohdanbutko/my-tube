import base64
import binascii
import json
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException


def encode_cursor(moment: datetime, video_id: UUID) -> str:
    """The last video of a page as an opaque string: URL-safe base64 of JSON. The client gives it back as `cursor`."""
    raw = json.dumps({"at": moment.isoformat(), "video_id": str(video_id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(value: str) -> tuple[datetime, UUID]:
    try:
        raw = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
        return datetime.fromisoformat(raw["at"]), UUID(raw["video_id"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=422, detail="the cursor is not one this service gave") from error
