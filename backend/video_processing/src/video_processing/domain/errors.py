class InvalidTransition(ValueError):
    """A job cannot make this move from the state it is in (a finished job, for one, stays finished)."""
