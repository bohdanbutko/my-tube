class UploadNotFound(Exception):
    """There is no such upload, or it is somebody else's; which of the two is never told."""


class QuotaExceeded(Exception):
    """The account has used what it may ask of the service (every upload and every try costs storage or work)."""


class UploadAlreadySent(Exception):
    """The upload was confirmed: the file is whole in the storage and the other services were told. It is not undone."""


class StorageUnavailable(Exception):
    """The object storage did not answer or refused. Not the fault of the user."""


class UploadIncomplete(Exception):
    """The upload cannot be finished yet: these parts are not in the storage (or not whole). Send them and ask again."""

    def __init__(self, missing: list[int]):
        super().__init__(f"parts missing: {missing}")
        self.missing = missing
