class InvalidTransition(ValueError):
    """A video cannot make this move from the status it is in (a ready video cannot fail)."""
