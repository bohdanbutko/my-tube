class UploadNotFound(Exception):
    """There is no such upload, or it is somebody else's; which of the two is never told."""


class StorageUnavailable(Exception):
    """The object storage did not answer or refused. Not the fault of the user."""
