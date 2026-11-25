class InvalidTransition(ValueError):
    """A video cannot make this move from the status it is in (a ready video cannot fail)."""


class ConcurrentChange(Exception):
    """The events of a video were changed by somebody else after this change read them: nothing was saved, and the
    change has to be decided again from what is stored now (optimistic concurrency, 0040)."""
