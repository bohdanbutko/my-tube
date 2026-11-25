class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    """The email or the password is wrong; which of the two is never told."""


class InvalidRefreshToken(Exception):
    """The refresh token is unknown, expired, or revoked; which of the three is never told."""


class InvalidAccessToken(Exception):
    """The access token is missing, forged, expired, or not ours; which of these is never told."""


class InvalidResetToken(Exception):
    """The link to set a new password is unknown, expired, or used; which of the three is never told."""
