class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    """The email or the password is wrong; which of the two is never told."""
