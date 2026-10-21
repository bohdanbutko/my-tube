from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine

from video_uploading.adapters.inbound.http.health import router as health_router
from video_uploading.adapters.inbound.http.ready import create_ready_router
from video_uploading.adapters.outbound.postgres.readiness import database_is_up
from video_uploading.settings import Settings

DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        yield
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))

    # Middlewares
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)

    return app
