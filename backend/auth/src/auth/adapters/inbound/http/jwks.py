from typing import Any

from fastapi import APIRouter, Response

CACHE_SECONDS = 300


def create_jwks_router(public_keys: list[dict[str, Any]]) -> APIRouter:
    """The public keys that verify the access tokens (a JWKS, RFC 7517), for every service that checks a token."""
    router = APIRouter()
    jwks = {"keys": public_keys}

    @router.get("/.well-known/jwks.json")
    def get_jwks(response: Response) -> dict[str, list[dict[str, Any]]]:
        # the services cache the keys; a key to be replaced is published next to the new one for that long
        response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
        return jwks

    return router
