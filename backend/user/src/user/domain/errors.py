class InvalidProfile(ValueError):
    """The name or the bio cannot be what the user wrote; `field` says which."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
