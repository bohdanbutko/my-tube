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
    different topics and arrive in any order, so each fills only its own part. `emailed` and `announced` are the result
    the author was already told by email and in the application, so a result that is delivered again, or learned twice,
    is told once in each way.
    """

    video_id: UUID
    author_id: UUID | None = None
    title: str | None = None
    outcome: Outcome | None = None
    failure_reason: str | None = None
    failure_message: str | None = None
    emailed: Outcome | None = None
    announced: Outcome | None = None

    def with_upload(self, author_id: UUID, title: str) -> VideoRecord:
        return replace(self, author_id=author_id, title=title)

    def with_ready(self) -> VideoRecord:
        return replace(self, outcome=Outcome.READY, failure_reason=None, failure_message=None)

    def with_failure(self, reason: str, message: str) -> VideoRecord:
        return replace(self, outcome=Outcome.FAILED, failure_reason=reason, failure_message=message)

    def _can_be_told(self, told: Outcome | None) -> bool:
        """There is a result that was not told (`told` is the one that was), and the author and the title are known."""
        known = self.author_id is not None and self.title is not None
        return known and self.outcome is not None and self.outcome != told

    def can_be_emailed(self) -> bool:
        return self._can_be_told(self.emailed)

    def with_email_sent(self) -> VideoRecord:
        return replace(self, emailed=self.outcome)

    def can_be_announced(self) -> bool:
        return self._can_be_told(self.announced)

    def with_announcement(self) -> VideoRecord:
        return replace(self, announced=self.outcome)
