from datetime import timedelta

from fastapi import Response

REFRESH_COOKIE = "refresh_token"


def set_refresh_cookie(response: Response, secret: str, lifetime: timedelta, secure: bool) -> None:
    """The refresh token goes to the browser as a cookie that scripts cannot read (0034)."""
    response.set_cookie(
        REFRESH_COOKIE,
        secret,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=secure,
        samesite="strict",
    )


def clear_refresh_cookie(response: Response, secure: bool) -> None:
    # the attributes are the same as when it was set, or the browser would not match the cookie it has to drop
    response.delete_cookie(REFRESH_COOKIE, httponly=True, secure=secure, samesite="strict")
