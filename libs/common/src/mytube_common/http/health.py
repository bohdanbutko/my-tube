from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Response

health_router = APIRouter()


@health_router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def create_ready_router(is_ready: Callable[[], Awaitable[bool]]) -> APIRouter:
    """/ready answers 503 until the dependencies of the service are available (0020)."""
    router = APIRouter()

    @router.get("/ready")
    async def ready(response: Response) -> dict[str, str]:
        if await is_ready():
            return {"status": "ok"}
        response.status_code = 503
        return {"status": "unavailable"}

    return router
