from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import UUID


class Outcome(StrEnum):
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class VideoRecord:
    """What the service knows of a video to tell its author about it.

    The author and the title come from `VideoUploaded`, the result from `VideoReady` or `VideoFailed`: the events are on
    different topics and arrive in any order, so each fills only its own part. `notified` is the result the author was
    already told, so a result that is delivered again, or learned twice, is told once.
    """

    video_id: UUID
    author_id: UUID | None = None
    title: str | None = None
    outcome: Outcome | None = None
    failure_reason: str | None = None
    failure_message: str | None = None
    notified: Outcome | None = None

    def with_upload(self, author_id: UUID, title: str) -> VideoRecord:
        return replace(self, author_id=author_id, title=title)

    def with_ready(self) -> VideoRecord:
        return replace(self, outcome=Outcome.READY, failure_reason=None, failure_message=None)

    def with_failure(self, reason: str, message: str) -> VideoRecord:
        return replace(self, outcome=Outcome.FAILED, failure_reason=reason, failure_message=message)

    def waits_for_a_message(self) -> bool:
        """There is a result the author has not been told."""
        return self.outcome is not None and self.outcome != self.notified

    def can_be_told(self) -> bool:
        """It waits for a message and the author and the title are known."""
        return self.waits_for_a_message() and self.author_id is not None and self.title is not None

    def told(self) -> VideoRecord:
        return replace(self, notified=self.outcome)
