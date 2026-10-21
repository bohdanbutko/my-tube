class InvalidUpload(ValueError):
    """A detail of the upload that the user gave is not acceptable; `field` names it."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


class InvalidParts(ValueError):
    """Parts that the file does not have were asked for."""
