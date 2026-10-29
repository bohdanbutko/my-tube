from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from video_catalog.application.queries.get_feed import GetFeedHandler
from video_catalog.application.queries.get_video_page import GetVideoPageHandler
from video_catalog.infrastructure.postgres.feed import PostgresFeedReadModel
from video_catalog.infrastructure.postgres.readiness import database_is_up
from video_catalog.infrastructure.postgres.video_page import PostgresVideoPageReadModel
from video_catalog.presentation.http.feed import create_feed_router
from video_catalog.presentation.http.health import router as health_router
from video_catalog.presentation.http.ready import create_ready_router
from video_catalog.presentation.http.video_page import create_video_page_router
from video_catalog.settings import Settings

DATABASE_CONNECT_TIMEOUT = 3  # seconds; a readiness check must not hang on a database that is down


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    engine = create_async_engine(settings.database_url, connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT})
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    app = FastAPI()
    app.include_router(health_router)
    app.include_router(create_ready_router(lambda: database_is_up(engine)))
    app.include_router(create_feed_router(GetFeedHandler(PostgresFeedReadModel(sessions))))
    app.include_router(create_video_page_router(GetVideoPageHandler(PostgresVideoPageReadModel(sessions))))
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)

    return app
