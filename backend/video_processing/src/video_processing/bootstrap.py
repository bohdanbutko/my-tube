from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mytube_common.observability import setup_observability
from sqlalchemy.ext.asyncio import create_async_engine

from video_processing.adapters.inbound.http.health import router as health_router
from video_processing.adapters.inbound.http.ready import create_ready_router
from video_processing.adapters.outbound.postgres.readiness import database_is_up
from video_processing.adapters.outbound.rabbitmq.readiness import broker_is_up
from video_processing.settings import Settings

DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})

    async def dependencies_are_up() -> bool:
        return await database_is_up(engine) and await broker_is_up(settings.rabbitmq_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        yield
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    setup_observability(app)

    # Routers
    app.include_router(health_router)
    app.include_router(create_ready_router(dependencies_are_up))

    # Middlewares
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)

    return app
