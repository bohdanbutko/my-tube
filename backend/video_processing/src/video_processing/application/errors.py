from video_processing.domain.events import FailureReason


class QueueUnavailable(Exception):
    """The queue of jobs did not take the job. Not the fault of the event: it is delivered again."""


class StorageUnavailable(Exception):
    """The object storage did not answer or refused. Not the fault of the video: the job is tried again."""


class ObjectNotFound(Exception):
    """The raw file is not in the storage (anymore)."""


class UnplayableMedia(Exception):
    """The file cannot be turned into a video that can be watched. `reason` is the name the event will carry."""

    def __init__(self, reason: FailureReason, message: str):
        super().__init__(message)
        self.reason = reason
        self.message = message
