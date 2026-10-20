class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    """The email or the password is wrong; which of the two is never told."""


class InvalidRefreshToken(Exception):
    """The refresh token is unknown, expired, or revoked; which of the three is never told."""
